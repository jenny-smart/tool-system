"""大掃除津貼設定 → 調薪資料 O 欄（時數津貼）與 AA:AF（大掃除承攬費）公式。

2026-12-04 Jenny：
- 每個地區、每個季別分兩個階段，第一階段＝PART1（AA:AC），第二階段＝PART2（AD:AF）。
- 每個階段依 0～5 星設定：年節加成平日、年節加成假日（只有桃園／新竹用）、2～3 個時數門檻的每小時加成。
- 時數門檻一律看當月 N 欄（排班時數）。
- 台北／台中：平日＝週末＝晚間＝本月時薪(X)＋年節加成＋時數加成。
- 桃園／新竹：平日＝X＋年節加成平日＋時數加成；週末＝X＋年節加成假日；沒有晚間（空白）。
- O 欄時數津貼：每個月份一組級距（例：12 月 115→2760…190→4560），只有 3～5 星；
  沒設定級距的月份不動 O 欄。上限（當月可勾班天數×8）只是參考，不影響計算。
- 星等取 W 欄（數字 0～5），與原公式相同。

設定存在主控表兩個分頁（不存在時自動建立並帶入台北／台中 2026 季、桃園／新竹 2027 季）：
  「大掃除津貼設定」：季別、地區、階段、起日、迄日、星等、年節加成平日、年節加成假日、門檻1、加成1、門檻2、加成2、門檻3、加成3
  「時數津貼級距」：地區、月份(YYYYMM)、門檻、金額
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

SETTINGS_SHEET = "大掃除津貼設定"
TIERS_SHEET = "時數津貼級距"
SETTINGS_HEADER = ["季別", "地區", "階段", "起日", "迄日", "星等", "年節加成平日", "年節加成假日",
                   "門檻1", "加成1", "門檻2", "加成2", "門檻3", "加成3"]
TIERS_HEADER = ["地區", "月份", "門檻", "金額"]

STARS = list(range(6))
MAX_TIERS = 3
WEEKEND_AREAS = {"桃園", "新竹"}           # 週末另有年節加成假日、沒有晚間
RESTRICTED_AREAS = {"桃園", "新竹"}        # 只開放 jenny@lemon
ADMIN_USER = "jenny@lemon"
ALL_AREAS = ["台北", "台中", "桃園", "新竹"]

PART_COLUMNS = {1: ("AA", "AB", "AC"), 2: ("AD", "AE", "AF")}   # 平日、週末、晚間
BASE_COL = "X"     # 本月時薪
STAR_COL = "W"     # 星等數字
HOURS_COL = "N"    # 排班時數
GRADE_COL = "C"    # 星等文字（O 欄只有 3～5 星）
ALLOWANCE_COL = "O"
ALLOWANCE_GRADES = ("5星", "4星", "3星")


def areas_for_user(username: str) -> list[str]:
    if (username or "").strip().lower() == ADMIN_USER:
        return list(ALL_AREAS)
    return [a for a in ALL_AREAS if a not in RESTRICTED_AREAS]


# ────────────────────────────────────────────────────────────
# 資料結構
# ────────────────────────────────────────────────────────────

@dataclass
class Phase:
    number: int                       # 1 或 2
    start: date
    end: date
    thresholds: list[float] = field(default_factory=list)          # 由小到大，最多 3 個
    weekday: dict[int, float] = field(default_factory=dict)        # 星等 → 年節加成平日
    holiday: dict[int, float] = field(default_factory=dict)        # 星等 → 年節加成假日
    tier_add: dict[int, list[float]] = field(default_factory=dict)  # 星等 → 各門檻每小時加成

    def overlaps(self, ym: str) -> bool:
        y, m = int(ym[:4]), int(ym[4:6])
        first, last = date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
        return self.start <= last and self.end >= first


@dataclass
class Season:
    label: str
    area: str
    phases: dict[int, Phase] = field(default_factory=dict)

    def overlaps(self, ym: str) -> bool:
        return any(p.overlaps(ym) for p in self.phases.values())


# ────────────────────────────────────────────────────────────
# 解析／輸出設定列
# ────────────────────────────────────────────────────────────

def _num(value: Any, default: float = 0.0) -> float:
    text = str(value if value is not None else "").replace(",", "").strip()
    if text == "":
        return default
    try:
        return float(text)
    except ValueError:
        return default


def _date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    m = re.match(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})", text)
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def _fmt_num(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def parse_settings(rows: list[list[Any]]) -> list[Season]:
    """「大掃除津貼設定」分頁（含標題列）→ Season 清單。"""
    if not rows:
        return []
    header = [str(h).strip() for h in rows[0]]
    idx = {h: i for i, h in enumerate(header)}

    def get(row, name):
        i = idx.get(name)
        return row[i] if i is not None and i < len(row) else ""

    seasons: dict[tuple[str, str], Season] = {}
    for row in rows[1:]:
        label, area = str(get(row, "季別")).strip(), str(get(row, "地區")).strip()
        number = int(_num(get(row, "階段"), 0))
        start, end = _date(get(row, "起日")), _date(get(row, "迄日"))
        if not label or not area or number not in (1, 2) or not start or not end:
            continue
        star = int(_num(get(row, "星等"), -1))
        if star not in STARS:
            continue
        season = seasons.setdefault((label, area), Season(label, area))
        phase = season.phases.get(number)
        if phase is None:
            thresholds = []
            for k in range(1, MAX_TIERS + 1):
                t = _num(get(row, f"門檻{k}"))
                if t > 0:
                    thresholds.append(t)
            phase = season.phases[number] = Phase(number, start, end, thresholds)
        phase.weekday[star] = _num(get(row, "年節加成平日"))
        phase.holiday[star] = _num(get(row, "年節加成假日"))
        phase.tier_add[star] = [_num(get(row, f"加成{k}")) for k in range(1, len(phase.thresholds) + 1)]
    return list(seasons.values())


def season_rows(season: Season) -> list[list[Any]]:
    out = []
    for number in sorted(season.phases):
        p = season.phases[number]
        for star in STARS:
            adds = p.tier_add.get(star, [])
            row = [season.label, season.area, number, p.start.strftime("%Y/%m/%d"), p.end.strftime("%Y/%m/%d"),
                   star, p.weekday.get(star, 0), p.holiday.get(star, 0)]
            for k in range(MAX_TIERS):
                row += ([p.thresholds[k], adds[k] if k < len(adds) else 0]
                        if k < len(p.thresholds) else ["", ""])
            out.append(row)
    return out


def parse_tiers(rows: list[list[Any]]) -> dict[tuple[str, str], list[tuple[float, float]]]:
    """「時數津貼級距」→ {(地區, YYYYMM): [(門檻, 金額), …]}（門檻由小到大）。"""
    out: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for row in rows[1:] if rows else []:
        row = list(row) + [""] * 4
        area, ym = str(row[0]).strip(), re.sub(r"\D", "", str(row[1]))
        hours, amount = _num(row[2]), _num(row[3])
        if area and len(ym) == 6 and hours > 0:
            out.setdefault((area, ym), []).append((hours, amount))
    return {k: sorted(v) for k, v in out.items()}


def find_season(seasons: list[Season], area: str, ym: str) -> Season | None:
    hits = [s for s in seasons if s.area == area and s.overlaps(ym)]
    return max(hits, key=lambda s: min(p.start for p in s.phases.values())) if hits else None


# ────────────────────────────────────────────────────────────
# 公式
# ────────────────────────────────────────────────────────────

def _star_value(values: dict[int, float], row: int) -> str:
    """依 W 欄星等取值；六個星等都一樣時直接寫數字。"""
    nums = [values.get(s, 0) for s in STARS]
    if len(set(nums)) == 1:
        return _fmt_num(nums[0])
    return f"CHOOSE(MIN(MAX(N({STAR_COL}{row}),0),5)+1,{','.join(_fmt_num(n) for n in nums)})"


def _hours_bonus(phase: Phase, row: int) -> str:
    if not phase.thresholds:
        return "0"
    expr = "0"
    for k, threshold in enumerate(phase.thresholds):           # 由小到大包起來，大門檻在最外層
        add = _star_value({s: (phase.tier_add.get(s, []) + [0] * MAX_TIERS)[k] for s in STARS}, row)
        expr = f"IF(N({HOURS_COL}{row})>={_fmt_num(threshold)},{add},{expr})"
    return expr


def part_formulas(phase: Phase, area: str, row: int) -> tuple[str, str, str]:
    """(平日, 週末, 晚間) 公式。"""
    weekday_col, weekend_col, _ = PART_COLUMNS[phase.number]
    weekday = f"={BASE_COL}{row}+{_star_value(phase.weekday, row)}+{_hours_bonus(phase, row)}"
    if area in WEEKEND_AREAS:
        weekend = f"={BASE_COL}{row}+{_star_value(phase.holiday, row)}"
        return weekday, weekend, ""
    return weekday, f"={weekday_col}{row}", f"={weekend_col}{row}"


def allowance_formula(tiers: list[tuple[float, float]], row: int) -> str:
    expr = '""'
    for hours, amount in sorted(tiers):                         # 大門檻在最外層
        expr = f"IF(N({HOURS_COL}{row})>={_fmt_num(hours)},{_fmt_num(amount)},{expr})"
    grades = ",".join(f'{GRADE_COL}{row}="{g}"' for g in ALLOWANCE_GRADES)
    return f'=IFNA(IF(OR({grades}),{expr},""),"")'


def build_updates(sheet_name: str, area: str, ym: str, end_row: int,
                  season: Season | None, tiers: list[tuple[float, float]] | None) -> list[dict[str, Any]]:
    """回傳 values.batchUpdate 的 data（每欄一個範圍）。沒有設定的部分不寫。"""
    data: list[dict[str, Any]] = []
    rows = range(3, end_row + 1)
    if end_row < 3:
        return data
    if tiers:
        data.append({"range": f"'{sheet_name}'!{ALLOWANCE_COL}3:{ALLOWANCE_COL}{end_row}",
                     "values": [[allowance_formula(tiers, r)] for r in rows]})
    if season:
        for number, phase in sorted(season.phases.items()):
            cols = PART_COLUMNS[number]
            block = [list(part_formulas(phase, area, r)) for r in rows]
            data.append({"range": f"'{sheet_name}'!{cols[0]}3:{cols[2]}{end_row}", "values": block})
    return data


# ────────────────────────────────────────────────────────────
# 讀寫主控表
# ────────────────────────────────────────────────────────────

def _sheets():
    from tools.common.config_loader import get_sheets_service
    return get_sheets_service()


def _master_id() -> str:
    from tools.common.config_loader import get_master_spreadsheet_id
    return get_master_spreadsheet_id()


def _ensure_tab(sheets, spreadsheet_id: str, title: str, header: list[str], seed: list[list[Any]]) -> None:
    meta = sheets.spreadsheets().get(spreadsheetId=spreadsheet_id, fields="sheets(properties(title))").execute()
    if any(s["properties"]["title"] == title for s in meta.get("sheets", [])):
        return
    sheets.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": [{"addSheet": {"properties": {"title": title}}}]},
    ).execute()
    sheets.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id, range=f"'{title}'!A1", valueInputOption="USER_ENTERED",
        body={"values": [header] + seed},
    ).execute()


def _read(sheets, spreadsheet_id: str, title: str) -> list[list[Any]]:
    res = sheets.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id, range=f"'{title}'!A:Z", valueRenderOption="FORMATTED_VALUE",
    ).execute()
    return res.get("values", [])


def _rewrite(sheets, spreadsheet_id: str, title: str, header: list[str], rows: list[list[Any]]) -> None:
    sheets.spreadsheets().values().clear(spreadsheetId=spreadsheet_id, range=f"'{title}'!A:Z", body={}).execute()
    sheets.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id, range=f"'{title}'!A1", valueInputOption="USER_ENTERED",
        body={"values": [header] + rows},
    ).execute()


def load_all(sheets=None, spreadsheet_id: str = "") -> tuple[list[Season], dict[tuple[str, str], list[tuple[float, float]]]]:
    sheets = sheets or _sheets()
    spreadsheet_id = spreadsheet_id or _master_id()
    _ensure_tab(sheets, spreadsheet_id, SETTINGS_SHEET, SETTINGS_HEADER, default_settings_rows())
    _ensure_tab(sheets, spreadsheet_id, TIERS_SHEET, TIERS_HEADER, default_tier_rows())
    return (parse_settings(_read(sheets, spreadsheet_id, SETTINGS_SHEET)),
            parse_tiers(_read(sheets, spreadsheet_id, TIERS_SHEET)))


def save_season(season: Season, sheets=None, spreadsheet_id: str = "") -> None:
    """取代同季別＋地區的設定列，其他列不動。"""
    sheets = sheets or _sheets()
    spreadsheet_id = spreadsheet_id or _master_id()
    load_all(sheets, spreadsheet_id)
    rows = _read(sheets, spreadsheet_id, SETTINGS_SHEET)[1:]
    keep = [r for r in rows if not (len(r) > 1 and str(r[0]).strip() == season.label
                                    and str(r[1]).strip() == season.area)]
    _rewrite(sheets, spreadsheet_id, SETTINGS_SHEET, SETTINGS_HEADER, keep + season_rows(season))


def save_tiers(area: str, tiers: dict[str, list[tuple[float, float]]], sheets=None, spreadsheet_id: str = "") -> None:
    """取代該地區所有月份級距。tiers：{YYYYMM: [(門檻, 金額)]}"""
    sheets = sheets or _sheets()
    spreadsheet_id = spreadsheet_id or _master_id()
    load_all(sheets, spreadsheet_id)
    rows = _read(sheets, spreadsheet_id, TIERS_SHEET)[1:]
    keep = [r for r in rows if not (r and str(r[0]).strip() == area)]
    new = [[area, ym, h, a] for ym in sorted(tiers) for h, a in sorted(tiers[ym]) if h > 0]
    _rewrite(sheets, spreadsheet_id, TIERS_SHEET, TIERS_HEADER, keep + new)


# ────────────────────────────────────────────────────────────
# 套用到調薪資料
# ────────────────────────────────────────────────────────────

def apply_to_sheet(sheets, spreadsheet_id: str, sheet_name: str, area: str, ym: str, end_row: int,
                   seasons=None, tiers=None) -> dict[str, Any]:
    if seasons is None or tiers is None:
        seasons, tiers = load_all()
    season = find_season(seasons, area, ym)
    month_tiers = tiers.get((area, ym))
    data = build_updates(sheet_name, area, ym, end_row, season, month_tiers)
    if data:
        sheets.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id, body={"valueInputOption": "USER_ENTERED", "data": data},
        ).execute()
    return {"season": season.label if season else "", "phases": sorted(season.phases) if season else [],
            "tiers": len(month_tiers or []), "rows": max(0, end_row - 2)}


def describe(result: dict[str, Any]) -> str:
    parts = []
    if result["phases"]:
        parts.append(f"大掃除 {result['season']} 季 階段{'、'.join(map(str, result['phases']))} → AA:AF")
    if result["tiers"]:
        parts.append(f"時數津貼 {result['tiers']} 級 → O 欄")
    return "；".join(parts) if parts else "本月沒有大掃除／時數津貼設定，未變更"


def staff_salary_file_id(area: str, year: int) -> str:
    """桃園／新竹：{YYYY}專員名冊薪資-{地區}（台北／台中用 systems.yaml 的 salary）。"""
    from tools.field_management.staff_profile import get_drive_service
    drive = get_drive_service()
    names = [f"{year}專員名冊薪資-{area}", f"{year}專員名冊薪資_{area}"]
    for name in names:
        res = drive.files().list(
            q=f"name = '{name}' and mimeType = 'application/vnd.google-apps.spreadsheet' and trashed = false",
            fields="files(id,name)", pageSize=5, supportsAllDrives=True, includeItemsFromAllDrives=True,
        ).execute()
        files = res.get("files", [])
        if files:
            return files[0]["id"]
    raise FileNotFoundError(f"找不到「{names[0]}」")


def apply_to_period(area: str, ym: str) -> dict[str, Any]:
    """畫面「套用大掃除設定」：把設定寫進 {ym}調薪資料（四個地區）。"""
    from tools.field_management import roster_raise as rr

    rr.validate_ym(ym)
    if area in ("台北", "台中"):
        cfg = rr.load_system_config(rr.SYSTEM_NAME)
        spreadsheet_id = rr.year_file_id(rr.get_spreadsheet_id(cfg, "salary", area), ym)
    else:
        spreadsheet_id = staff_salary_file_id(area, int(ym[:4]))
    sheet_name = f"{ym}{rr.RAISE_SHEET_SUFFIX}"
    sheets = rr.get_sheets_service()
    if not rr.find_sheet_props(rr.get_sheet_props_list(sheets, spreadsheet_id), sheet_name):
        raise RuntimeError(f"找不到工作表：{sheet_name}")
    end_row = rr.get_raise_last_row_by_column_b(sheets, spreadsheet_id, sheet_name)
    result = apply_to_sheet(sheets, spreadsheet_id, sheet_name, area, ym, end_row)
    result["sheet"] = sheet_name
    return result


# ────────────────────────────────────────────────────────────
# 範例（建立分頁時帶入；之後以分頁為準）
# ────────────────────────────────────────────────────────────

def _phase(number, start, end, thresholds, weekday, holiday, adds) -> Phase:
    return Phase(number, start, end, list(thresholds),
                 dict(zip(STARS, weekday)), dict(zip(STARS, holiday)),
                 {s: list(a) for s, a in zip(STARS, adds)})


def default_seasons() -> list[Season]:
    p1 = (date(2026, 12, 15), date(2027, 1, 21))
    p2 = (date(2027, 1, 22), date(2027, 2, 4))
    star_add = [10, 20, 20, 30, 30, 30]
    taipei = Season("2026", "台北", {
        1: _phase(1, *p1, [100, 130], star_add, [0] * 6, [[25, 35]] * 3 + [[35, 45]] * 3),
        2: _phase(2, *p2, [100, 130], star_add, [0] * 6, [[35, 45]] * 3 + [[45, 55]] * 3),
    })
    holiday = [45, 45, 55, 55, 65, 65]
    taoyuan = Season("2027", "桃園", {
        1: _phase(1, *p1, [90, 120, 150], star_add, holiday, [[15, 25, 35]] * 6),
        2: _phase(2, *p2, [75, 90, 113], star_add, holiday, [[20, 30, 40]] * 6),
    })
    taichung = Season("2026", "台中", {   # 年節期間無額外週末加成
        1: _phase(1, *p1, [75, 90], star_add, [0] * 6, [[25, 35]] * 3 + [[35, 45]] * 3),
        2: _phase(2, *p2, [75, 90], star_add, [0] * 6, [[35, 45]] * 3 + [[45, 55]] * 3),
    })
    hsinchu = Season("2027", "新竹", {
        1: _phase(1, *p1, [60, 90, 120], star_add, holiday, [[15, 25, 35]] * 6),
        2: _phase(2, *p2, [60, 75, 90], star_add, holiday, [[20, 30, 40]] * 6),
    })
    return [taipei, taichung, taoyuan, hsinchu]


def default_settings_rows() -> list[list[Any]]:
    return [row for s in default_seasons() for row in season_rows(s)]


def default_tier_rows() -> list[list[Any]]:
    base = [(115, 2760), (140, 3360), (160, 3840), (190, 4560)]
    months = {"202612": base, "202701": base + [(216, 5184), (240, 5760)],
              "202702": [(90, 2160), (115, 2760), (140, 3360), (160, 3840)]}
    return [["台北", ym, h, a] for ym, tiers in months.items() for h, a in tiers]
