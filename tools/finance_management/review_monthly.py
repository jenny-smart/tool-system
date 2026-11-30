"""年度review 每月整理（每月 1 日排程；「當月」＝上個月，例如 11/1 做 2026.10）。

1. layout()：整理各區財報／{YYYY}review 分頁的欄位顯示（2026-11-04 與 Jenny 確認）
   - 先清掉月份欄範圍內所有舊的欄位分組、取消隱藏（舊程式只會疊分組，越疊越亂）
   - 期別（含）以前：每月只顯示「預估」（實際收起）
   - 期別之後：實際、預估都收起
   - 年度合計「YYYY實際」收起（各地區到 Z 欄、年度review 到 AA 欄）；「YYYY預估」顯示
   收起＝連續的欄位分成一組並隱藏（保留展開箭頭）。
2. 年度預估合計欄公式範圍調整到期別：各地區分頁 AA 欄、年度review 分頁 AB 欄
   （=SUMIF(B$1:{期別預估欄}2,"*預估*",B2:{期別預估欄}2)；沿用 review_update.apply_review_formula_updates）。
   不預覽，直接寫入（每格改動記在主控表「年度review公式調整記錄」）。
3. sync_cash_gap_block()（由現金缺口排程呼叫，不在 run_all 裡）：把上個月的儲值金彙整、現金缺口試算寫進 review 檔「現金缺口」分頁該月的區塊
   - 區塊：每 8 欄一塊（標題欄＋台北／台中／桃園／新竹／高雄／ALL），1 月從 I 欄開始，每月往右 8 欄
   - 第 2 列日期改成月底
   - 第 3～10 列：儲值金彙整檔「VIP總表」O3:U10 整塊（格式相同）
   - 現金餘額＝富邦餘額＋元大餘額；藍新ATM／信用卡／ATM／家電／水洗服務金額＝預收款金額；
     內勤薪資；專員薪資＝專員承攬費；行銷費用＝廣告＋服務；2%支出；營業稅；相關費用＝藍新發票金額；
     年終費用；春酒費用（都從主控表「現金缺口試算」讀，要先算好同一個期別）
   - 現金總金額、待支出費用加總、實際現金餘額、現金缺口是公式：空白才補，不覆蓋
   - 讀到「錯誤：…」的格子不寫，列在結果裡
"""
from __future__ import annotations

import re
from calendar import monthrange
from datetime import date
from typing import Callable, Optional

REVIEW_SHEETS = ["台北", "台中", "桃園", "新竹", "高雄", "年度review"]
CASH_GAP_REVIEW_SHEET = "現金缺口"
BLOCK_START_COL = 8  # I 欄＝1 月區塊的標題欄（0-based）
BLOCK_WIDTH = 8
AREAS = ["台北", "台中", "桃園", "新竹", "高雄"]
VIP_SUMMARY_SHEET = "VIP總表"
VIP_SUMMARY_RANGE = "O3:U10"
VIP_SUMMARY_DATE_RANGE = "O2:U10"  # 第 2 列是日期（＝台北儲值金結算 W1），用來確認是這個月的

_MONTH_RE = re.compile(r"^(\d{2,4})\.(\d{1,2})(實際|預估)$")
_YEAR_RE = re.compile(r"^(\d{4})(實際|預估)$")


# ── 1. 欄位顯示 ─────────────────────────────────────

def classify_header(header_row: list) -> dict[int, tuple]:
    """{欄 index: ("month", 實際/預估, (年, 月)) 或 ("year", 實際/預估, 年)}"""
    result = {}
    for idx, value in enumerate(header_row):
        text = str(value).strip()
        if m := _MONTH_RE.match(text):
            year = int(m.group(1)) if len(m.group(1)) == 4 else 2000 + int(m.group(1))
            result[idx] = ("month", m.group(3), (year, int(m.group(2))))
        elif m := _YEAR_RE.match(text):
            result[idx] = ("year", m.group(2), int(m.group(1)))
    return result


def hidden_columns(columns: dict[int, tuple], target: tuple[int, int], last_index: Optional[int] = None) -> list[int]:
    """期別（含）以前只看預估；期別之後全收；年度實際合計收起、年度預估合計顯示。
    last_index（0-based）：只收到這一欄為止（各地區 Z 欄、年度review AA 欄）。"""
    hidden = []
    for idx, (kind, label, ym) in sorted(columns.items()):
        if last_index is not None and idx > last_index:
            continue
        if label == "實際":
            hidden.append(idx)
        elif kind == "month" and ym > target:
            hidden.append(idx)
    return hidden


def runs(indexes: list[int]) -> list[tuple[int, int]]:
    """連續欄位合成 [start, end) 區段。"""
    result: list[list[int]] = []
    for idx in sorted(indexes):
        if result and result[-1][1] == idx:
            result[-1][1] = idx + 1
        else:
            result.append([idx, idx + 1])
    return [tuple(r) for r in result]


def layout_requests(sheet_id: int, columns: dict[int, tuple], groups: list[dict],
                    target: tuple[int, int], last_index: Optional[int] = None) -> tuple[list[dict], list[dict], int]:
    """回傳 (清除用 requests, 重新分組用 requests, 收起的欄數)。只動月份欄範圍內的分組。"""
    if not columns:
        return [], [], 0
    span = (min(columns), max(columns) + 1)
    rng = lambda start, end: {"sheetId": sheet_id, "dimension": "COLUMNS",  # noqa: E731
                              "startIndex": start, "endIndex": end}
    mine = [g for g in groups if span[0] <= g["range"]["startIndex"] and g["range"]["endIndex"] <= span[1]]
    clear = [{"deleteDimensionGroup": {"range": rng(g["range"]["startIndex"], g["range"]["endIndex"])}}
             for g in sorted(mine, key=lambda g: -g.get("depth", 1))]
    clear.append({"updateDimensionProperties": {"range": rng(*span), "properties": {"hiddenByUser": False},
                                                "fields": "hiddenByUser"}})
    hide = hidden_columns(columns, target, last_index)
    regroup = []
    for start, end in runs(hide):
        regroup.append({"addDimensionGroup": {"range": rng(start, end)}})
        regroup.append({"updateDimensionProperties": {"range": rng(start, end), "properties": {"hiddenByUser": True},
                                                      "fields": "hiddenByUser"}})
    return clear, regroup, len(hide)


def review_service():
    """review 檔用 Jenny 的 OAuth 寫入：服務帳號沒有 2026目標及review 的編輯權限（Mac 上實際 403）。
    沒有 OAuth 設定時才退回服務帳號。"""
    try:
        from services.google_auth import get_sheets_service as oauth_sheets

        return oauth_sheets()
    except Exception:
        from tools.common.config_loader import get_sheets_service

        return get_sheets_service()


def letter_index(letters: str) -> int:
    """欄位字母 → 0-based index。"""
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch) - 64)
    return index - 1


def layout(area: str, period: str, log: Callable[[str], None] = print) -> int:
    from tools.finance_management.review_update import _resolve_location, total_formula_column

    last_index = letter_index(total_formula_column(area)) - 1  # 預估合計欄的前一欄（Z／AA）

    spreadsheet_id, title = _resolve_location(area, period)
    service = review_service()
    header = service.spreadsheets().values().get(spreadsheetId=spreadsheet_id, range=f"'{title}'!1:1",
                                                 valueRenderOption="FORMATTED_VALUE").execute().get("values", [[]])
    columns = classify_header(header[0] if header else [])
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id,
                                      fields="sheets(properties(sheetId,title),columnGroups)").execute()
    sheet = next(s for s in meta.get("sheets", []) if s["properties"]["title"] == title)
    clear, regroup, hidden = layout_requests(sheet["properties"]["sheetId"], columns, sheet.get("columnGroups", []),
                                             (int(period[:4]), int(period[4:])), last_index)
    if clear:
        service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": clear}).execute()
    if regroup:
        service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": regroup}).execute()
    log(f"【{title}】欄位整理完成：收起 {hidden} 欄（{period[:4]}.{period[4:]} 以前只看預估）")
    return hidden


# ── 3. 現金缺口區塊 ──────────────────────────────────

def column_letter(index: int) -> str:
    """0-based index → 欄位字母。"""
    letters, index = "", index + 1
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def block_start(month: int) -> int:
    return BLOCK_START_COL + BLOCK_WIDTH * (month - 1)


# 現金缺口區塊列號 → (標題, 現金缺口試算的列標題（多個＝加總）)
CASH_ROWS = {
    14: ("現金餘額", ("富邦餘額", "元大餘額")),
    15: ("藍新ATM服務金額", ("藍新ATM服務金額",)),
    16: ("信用卡服務金額", ("信用卡服務金額",)),
    17: ("ATM服務金額", ("ATM服務金額",)),
    18: ("家電服務金額", ("家電服務金額",)),
    19: ("水洗服務金額", ("水洗服務金額",)),
    21: ("內勤薪資", ("內勤薪資",)),
    22: ("專員薪資", ("專員承攬費",)),
    23: ("行銷費用", ("行銷費用(廣告)", "行銷費用(服務)")),
    24: ("2%支出", ("2%",)),
    25: ("營業稅", ("營業稅",)),
    27: ("年終費用", ("年終費用",)),
    28: ("春酒費用", ("春酒費用",)),
    # 2026-11 Jenny：藍新發票金額不放「相關費用」（26 列不動），改貼 38；藍新帳務（本次剩餘金額）貼 39～40
    38: ("藍新發票金額", ("藍新發票金額",)),
}
# 照原樣貼、空白不貼（還沒查的地區、高雄跟新竹同帳號不查）
TEXT_ROWS = {39: ("藍新帳務日期", "藍新帳務日期"), 40: ("藍新帳務金額", "藍新帳務金額")}
CLEAR_ROWS = (26,)  # 相關費用：Jenny 要空白（2026-11）
TEXT_LABELS = {source for _label, source in TEXT_ROWS.values()}
LAST_BLOCK_ROW = 40
OPTIONAL_ROWS: set[int] = set()
# 公式列：空白才補（{c}＝該欄字母）
FORMULA_ROWS = {
    20: "={c}14-SUM({c}15:{c}19)",
    29: "=SUM({c}21:{c}28)",
    32: "={c}20-{c}29+{c}30+{c}31",
    33: "={c}32-{c}10",
}


def _number(value) -> Optional[float]:
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").replace(",", "").strip()
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return None  # 「錯誤：…」之類


def _cash_label(value) -> str:
    """現金缺口試算 A 欄標題；「2%」那格是數字 0.02（UNFORMATTED_VALUE 讀回來不是「2%」）。"""
    if isinstance(value, (int, float)) and abs(float(value) - 0.02) < 1e-9:
        return "2%"
    text = str(value or "").strip()
    return "2%" if text in ("0.02", "2%") else text


def cash_gap_values(values: list[list]) -> dict[str, dict[str, Optional[float]]]:
    """現金缺口試算（A 標題、B～F 台北～高雄）→ {標題: {地區: 數字或 None（錯誤）}}"""
    header = [str(v).strip() for v in (values[0] if values else [])]
    cols = {area: header.index(area) for area in AREAS if area in header}
    table = {}
    for row in values[2:]:
        label = _cash_label(row[0] if row else "")
        if label in TEXT_LABELS:
            table[label] = {area: str(row[i]).strip() if i < len(row) else "" for area, i in cols.items()}
        elif label:
            table[label] = {area: _number(row[i] if i < len(row) else "") for area, i in cols.items()}
    return table


def build_block_updates(title: str, month_end: date, vip_block: list[list], cash: Optional[dict], existing: list[list],
                        period_label: str, include_vip: bool = True) -> tuple[list[dict], list[str]]:
    """純邏輯：回傳 (values batchUpdate 的 data, 略過的格子說明)。existing＝區塊目前的公式（從第 1 列起）。
    include_vip=False：不寫儲值金那幾列；cash=None：不寫現金缺口那幾列（儲值金彙整做完先貼儲值金）。"""
    start = block_start(month_end.month)
    label_col = column_letter(start)
    area_cols = {area: column_letter(start + 1 + i) for i, area in enumerate(AREAS)}
    all_col = column_letter(start + 6)
    data, skipped = [], []
    date_text = f"{month_end.year}/{month_end.month}/{month_end.day}"
    data.append({"range": f"'{title}'!{label_col}2:{all_col}2", "values": [[date_text] * 7]})
    if not include_vip:
        pass
    elif vip_block:
        data.append({"range": f"'{title}'!{label_col}3:{all_col}10", "values": vip_block})
    else:
        skipped.append("儲值金彙整（找不到 VIP總表）")
    if cash is None:
        return data, skipped
    for row, (label, sources) in CASH_ROWS.items():
        if row in OPTIONAL_ROWS and not any(src in cash for src in sources):
            continue  # 還沒查藍新帳務：這列先不貼
        values = [label]
        for area in AREAS:
            parts = [cash.get(src, {}).get(area) for src in sources]
            if any(p is None for p in parts):
                skipped.append(f"{area} {label}")
                values.append(None)
            else:
                values.append(round(sum(parts)))
        for i, value in enumerate(values):
            col = label_col if i == 0 else area_cols[AREAS[i - 1]]
            if value is not None:
                data.append({"range": f"'{title}'!{col}{row}", "values": [[value]]})
    for row in CLEAR_ROWS:
        data.append({"range": f"'{title}'!{area_cols[AREAS[0]]}{row}:{area_cols[AREAS[-1]]}{row}",
                     "values": [[""] * len(AREAS)]})
    for row, (label, source) in TEXT_ROWS.items():
        data.append({"range": f"'{title}'!{label_col}{row}", "values": [[label]]})
        for area in AREAS:
            text = cash.get(source, {}).get(area, "")
            if text:
                data.append({"range": f"'{title}'!{area_cols[area]}{row}", "values": [[text]]})
    data.append({"range": f"'{title}'!{label_col}33", "values": [[f"{period_label}-現金缺口"]]})
    for row, formula in FORMULA_ROWS.items():
        current = existing[row - 1] if row - 1 < len(existing) else []
        for i, area in enumerate(AREAS):
            cell = current[1 + i] if 1 + i < len(current) else ""
            if str(cell).strip() == "":
                data.append({"range": f"'{title}'!{area_cols[area]}{row}",
                             "values": [[formula.format(c=area_cols[area])]]})
    return data, skipped


def _find_vip_summary(period: str) -> Optional[str]:
    from services.google_auth import get_drive_service

    name = f"{period}VIP儲值金彙整"
    files = get_drive_service().files().list(
        q=f"name='{name}' and mimeType='application/vnd.google-apps.spreadsheet' and trashed=false",
        fields="files(id,name,modifiedTime)", orderBy="modifiedTime desc", pageSize=5,
        supportsAllDrives=True, includeItemsFromAllDrives=True).execute().get("files", [])
    return files[0]["id"] if files else None


def vip_summary_block(period: str, month_end: date, log: Callable[[str], None] = print) -> list[list]:
    """讀彙整檔 VIP總表 O3:U10；VIP總表 O2（＝台北儲值金結算 W1＝彙整當天）不在這個月＝還沒彙整（是上個月複製來的），不讀。
    月中試跑（11/15 跑 202611）O2＝11/15，一樣貼到 review 11 月；12/13 補跑 202611 時 O2＝12/13，不貼。"""
    from services.google_auth import get_sheets_service as oauth_sheets

    vip_id = _find_vip_summary(period)
    if not vip_id:
        log(f"⚠️ 找不到 {period}VIP儲值金彙整，儲值金那幾列先不寫")
        return []
    raw = oauth_sheets().spreadsheets().values().get(
        spreadsheetId=vip_id, range=f"'{VIP_SUMMARY_SHEET}'!{VIP_SUMMARY_DATE_RANGE}",
        valueRenderOption="UNFORMATTED_VALUE", dateTimeRenderOption="FORMATTED_STRING").execute().get("values", [])
    if not same_month(raw[0][0] if raw and raw[0] else "", month_end):
        log(f"⚠️ {period}VIP儲值金彙整 的 VIP總表 日期是 {raw[0][0] if raw and raw[0] else '空白'}，"
            f"不是 {month_end:%Y/%m} 的日期（還沒彙整完），儲值金那幾列先不寫")
        return []
    return raw[1:]


def same_month(value, month_end: date) -> bool:
    """value 是 month_end 那個月、而且不晚於月底的日期。"""
    text = str(value or "").strip().replace("-", "/")
    try:
        y, m, d = (int(x) for x in text.split(" ")[0].split("/"))
    except ValueError:
        return False
    return (y, m) == (month_end.year, month_end.month) and 1 <= d <= month_end.day


def same_day(value, day: date) -> bool:
    text = str(value or "").strip().replace("-", "/")
    try:
        y, m, d = (int(x) for x in text.split(" ")[0].split("/"))
    except ValueError:
        return False
    return (y, m, d) == (day.year, day.month, day.day)


def sync_cash_gap_block(period: str, log: Callable[[str], None] = print, part: str = "all") -> list[str]:
    """寫入 review 檔「現金缺口」分頁 period 那個月的區塊；回傳略過的格子。
    part："vip"＝只貼儲值金彙整（儲值金完整流程做完）；"cash"＝只貼現金缺口試算（現金缺口算完）；"all"＝兩個都貼。"""
    from tools.common.config_loader import get_master_spreadsheet_id, get_sheets_service
    from tools.finance_management.cash_gap import CASH_GAP_SHEET_NAME

    year, month = int(period[:4]), int(period[4:])
    month_end = date(year, month, monthrange(year, month)[1])
    service = get_sheets_service()
    cash = None
    if part in ("all", "cash"):
        cash = _read_cash_gap(service, get_master_spreadsheet_id(), CASH_GAP_SHEET_NAME, period, month_end)
    vip_block = vip_summary_block(period, month_end, log) if part in ("all", "vip") else []
    if part == "vip" and not vip_block:
        raise RuntimeError(f"{period}VIP儲值金彙整 還沒彙整完，沒有貼到 review")
    return _write_block(period, month_end, vip_block, cash, part != "cash", log)


def _read_cash_gap(service, master_id: str, sheet: str, period: str, month_end: date) -> dict:
    cash_raw = service.spreadsheets().values().get(
        spreadsheetId=master_id, range=f"'{sheet}'!A1:G30",
        valueRenderOption="UNFORMATTED_VALUE", dateTimeRenderOption="FORMATTED_STRING").execute().get("values", [])
    cash_date = str(cash_raw[1][1]).strip() if len(cash_raw) > 1 and len(cash_raw[1]) > 1 else ""
    if cash_date.replace("-", "/") != month_end.strftime("%Y/%m/%d"):
        raise RuntimeError(f"現金缺口試算目前是 {cash_date or '空白'}，不是 {month_end:%Y/%m/%d}；請先算 {period} 的現金缺口")
    cash = cash_gap_values(cash_raw)
    try:  # 藍新帳務金額是「=可提領餘額+待撥款」公式：review 也貼公式
        formulas = service.spreadsheets().values().get(
            spreadsheetId=master_id, range=f"'{sheet}'!A1:G30", valueRenderOption="FORMULA").execute().get("values", [])
        keep_formulas(cash, cash_gap_values(formulas))
    except Exception:
        pass
    return cash


def keep_formulas(cash: dict, formulas: dict, labels=("藍新帳務金額",)) -> None:
    """文字列（藍新帳務金額）原本是公式的格子，改用公式貼。"""
    for label in labels:
        for area, value in (formulas.get(label) or {}).items():
            if isinstance(value, str) and value.startswith("="):
                cash.setdefault(label, {})[area] = value


def _write_block(period: str, month_end: date, vip_block: list[list], cash: Optional[dict], include_vip: bool,
                 log: Callable[[str], None]) -> list[str]:
    from tools.finance_management.statement_registry import review_spreadsheet_id

    year, month = month_end.year, month_end.month
    review_id = review_spreadsheet_id(year)  # 12 月資料在 1 月才貼，仍寫進 12 月所屬年度的檔
    start = block_start(month)
    first, last = column_letter(start), column_letter(start + 6)
    service = review_service()
    existing = service.spreadsheets().values().get(
        spreadsheetId=review_id, range=f"'{CASH_GAP_REVIEW_SHEET}'!{first}1:{last}{LAST_BLOCK_ROW}",
        valueRenderOption="FORMULA").execute().get("values", [])
    header = existing[0] if existing else []
    if [str(v).strip() for v in header[1:6]] != AREAS:
        raise RuntimeError(f"「{CASH_GAP_REVIEW_SHEET}」{first}～{last} 第 1 列不是 台北～高雄，區塊位置不對，先不寫入")
    data, skipped = build_block_updates(CASH_GAP_REVIEW_SHEET, month_end, vip_block, cash, existing,
                                        f"{year}/{month:02d}", include_vip=include_vip)
    service.spreadsheets().values().batchUpdate(
        spreadsheetId=review_id, body={"valueInputOption": "USER_ENTERED", "data": data}).execute()
    what = "儲值金＋現金缺口" if include_vip and cash is not None else "儲值金" if include_vip else "現金缺口"
    log(f"【review 現金缺口】{year}/{month:02d} {what}（{first}～{last}）已貼上" +
        (f"；略過：{'、'.join(skipped)}" if skipped else ""))
    return skipped


def paste_to_review(period: str, part: str, log: Callable[[str], None] = print) -> bool:
    """儲值金彙整／現金缺口做完就貼到 review「現金缺口」該月欄位；失敗只提醒，不讓原本的流程失敗。"""
    try:
        sync_cash_gap_block(period, log=log, part=part)
        return True
    except Exception as exc:
        log(f"⚠️ review「{CASH_GAP_REVIEW_SHEET}」{'儲值金' if part == 'vip' else '現金缺口'}沒貼上：{exc}")
        return False


# ── 全部 ─────────────────────────────────────────────

def run_all(period: str, log: Callable[[str], None] = print, include_cash_gap: bool = False,
            areas: Optional[list[str]] = None) -> list[str]:
    """年度review：每個分頁 年度預估合計欄公式調整 → 欄位顯示。回傳失敗清單（空＝全部成功）。
    現金缺口區塊改由現金缺口排程（08:30）貼上；include_cash_gap=True 才在這裡一起貼。"""
    from tools.finance_management import review_update
    from tools.finance_management.review_update import apply_review_formula_updates, total_formula_column

    review_update.get_sheets_service = review_service  # 公式調整也用 OAuth 寫 review 檔
    failures = []
    year_month = f"{period[:4]}.{period[4:]}"
    for area in areas or REVIEW_SHEETS:
        column = total_formula_column(area)
        try:
            changed = apply_review_formula_updates(area, year_month, column)["changed"]
            log(f"【{area}】{column} 欄預估公式調整到 {year_month}預估：{changed} 格")
        except Exception as exc:
            failures.append(f"{area} 公式調整：{exc}")
            log(f"❌ {area} 預估公式調整失敗：{exc}")
        try:
            layout(area, period, log=log)
        except Exception as exc:
            failures.append(f"{area} 欄位整理：{exc}")
            log(f"❌ {area} 欄位整理失敗：{exc}")
    if include_cash_gap:
        try:
            sync_cash_gap_block(period, log=log)
        except Exception as exc:
            failures.append(f"現金缺口區塊：{exc}")
            log(f"❌ 現金缺口區塊寫入失敗：{exc}")
    return failures
