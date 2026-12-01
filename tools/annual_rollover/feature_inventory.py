"""新年度功能盤點表：逐一確認 tool-system／salary-system／order-system（orders-system）
每個跟年度有關的功能，在新年度找得到該用的年度檔、會用到新年度檔。

結果寫到主控表「{年度}新年度功能盤點」分頁（每次覆蓋結果，但保留使用者勾的「已確認」與「備註」）。
由 toolapp「新年度盤點與切換」→「新年度功能盤點表」執行；「生成新年度」執行（非預覽）後也會自動更新。

每個功能列出它依賴的年度檔／設定（Dep），依找法判斷：
  root     ：程式一律依「年度根目錄設定」找當年度檔（root_file_id／locate）→ 找得到就 OK
  choose   ：依 K 欄模式（choose_file_id）→ 找得到且模式是「根目錄」才會用新年度檔，
             否則仍用原設定 ID（舊年度檔），標「待切換」
  period   ：salary-system 依期別年份找同名年度檔、找不到再用根目錄（cfg_for_period）→ 找得到就 OK
  config   ：tool-system config/systems.yaml 設定 ID，依期別年份找同名新年度檔（file_for_year）
  generate ：要先跑「生成新年度」該功能（看「生成新年度Log」）
  param    ：主控表「參數設定」年度參數要改成新年度
  calendar ：辦公日曆 json 要有新年度（每年 12/25 起自動補）
  id_table ：各系統「年度工作檔ID_GID總表」要有新年度欄位、K1 參照年度切到新年度
  manual   ：程式無法自動檢查，列出來人工確認
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from tools.common import year_roots

TZ = ZoneInfo("Asia/Taipei")
SHEET_TITLE = "{year}新年度功能盤點"
HEADERS = ["系統", "功能", "地區", "檢查項目", "找法", "結果", "新年度檔／說明", "處理方式",
           "已確認", "備註", "盤點時間"]
CONFIRM_COL = HEADERS.index("已確認")
NOTE_COL = HEADERS.index("備註")

OK = "OK"
TODO = "需處理"
PENDING = "待切換"
MANUAL = "人工確認"
STATUS_ORDER = {TODO: 0, PENDING: 1, MANUAL: 2, OK: 3}

CALENDAR_FILE = Path(__file__).resolve().parents[1] / "orders_system" / "config" / "taiwan_work_calendar.json"
SYSTEMS_YAML = Path(__file__).resolve().parents[2] / "config" / "systems.yaml"

# 各系統「年度工作檔ID_GID總表」所在試算表（主控表自己若有這張分頁也一併檢查）
ID_TABLES = {
    "salary-system": "1GdW3FSZ0s3TGeYiNx3JtYvED_RRfJjiFYwLFeYHZ1hA",
    "orders-system": "1nnbpR1s-VYeClpmIbYjKfi3IiDWtBUBXuXUjQhhgYT0",
}
ID_TABLE_SHEET = "年度工作檔ID_GID總表"
ID_TABLE_HEADER_ROW = 3

TPE_TCH_KH = ["台北", "台中", "高雄"]
TY_HC = ["桃園", "新竹"]
ALL5 = ["台北", "台中", "桃園", "新竹", "高雄"]


@dataclass
class Dep:
    kind: str
    target: str = ""                       # 類別／生成功能名稱／參數項目／說明
    areas: Optional[List[str]] = None      # None：依「年度根目錄設定」該類別列的地區
    index: int = 0                         # 同一列第幾個檔名
    label: str = ""                        # 檢查項目顯示文字（空白時自動產生）


@dataclass
class Feature:
    system: str
    name: str
    deps: List[Dep] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 功能登記表：新增跟年度有關的功能時，在這裡補一筆
# ---------------------------------------------------------------------------
FEATURES: List[Feature] = [
    # ---------------- 生成新年度（tool-system） ----------------
    Feature("tool-system", "生成新年度｜財務報表", [Dep("generate", "財務報表")]),
    Feature("tool-system", "生成新年度｜內勤表單", [Dep("generate", "內勤表單")]),
    Feature("tool-system", "生成新年度｜專員名冊/薪資檔", [Dep("generate", "專員表單")]),
    Feature("tool-system", "生成新年度｜服務分潤表（{Y}專員承攬服務費）", [Dep("generate", "服務分潤表")]),
    Feature("tool-system", "生成新年度｜內勤薪資", [Dep("generate", "內勤薪資")]),
    Feature("tool-system", "生成新年度｜行銷費用總管理（{Y}廣告／{Y}總表）", [Dep("generate", "行銷費用總管理")]),
    Feature("tool-system", "生成新年度｜清潔用品", [Dep("generate", "清潔用品")]),
    Feature("tool-system", "內勤表單換年整理（1/1：評價預約、補分頁）",
            [Dep("manual", "1/1 執行「新年度盤點與切換」→「內勤表單換年整理」")]),

    # ---------------- 財務管理（tool-system） ----------------
    Feature("tool-system", "富邦／元大明細下載 → 財報 富邦更新／元大更新", [Dep("root", "財報")]),
    Feature("tool-system", "富邦更新 L 欄查 ATM（內勤工作表單 ATM 分頁）", [Dep("root", "內勤工作表單")]),
    Feature("tool-system", "財報設定（請款記錄、財報分錄、固定費用）", [Dep("choose", "財報")]),
    Feature("tool-system", "年度review", [Dep("choose", "目標及review", ["共用"]),
                                         Dep("param", "財務管理｜年度review｜年度彙總列代號")]),
    Feature("tool-system", "營收總表 → 財報", [Dep("root", "營業額總表")]),
    Feature("tool-system", "內部請款登記（請款／押金／清潔用品／藍新快速收款／清潔異動）", [
        Dep("choose", "財報"),
        Dep("choose", "名冊薪資", TY_HC, 1, "名冊薪資第 2 檔（支出明細，押金退款）"),
        Dep("choose", "清潔用品", ["台北"]),
        Dep("choose", "內勤工作表單", TPE_TCH_KH),
        Dep("choose", "服務異動", TY_HC),
    ]),
    Feature("tool-system", "現金缺口試算（內勤薪資）",
            [Dep("manual", "config/cash_gap_salary.yaml fallback_period：新年度薪資總表建好後確認是否仍需要")]),

    # ---------------- 服務管理（tool-system） ----------------
    Feature("tool-system", "大掃除通知（設定檔／通知檔）", [
        Dep("choose", "大掃除", ["共用"], 0, "大掃除設定檔"),
        Dep("choose", "大掃除", ["共用"], 1, "大掃除通知檔"),
        Dep("manual", "台北內勤工作表單「{P}大掃除」分頁改名「{Y}大掃除」"),
    ]),
    Feature("tool-system", "預約檢查（booking gate）", [Dep("choose", "內勤工作表單", TPE_TCH_KH)]),

    # ---------------- 外場排程（tool-system） ----------------
    Feature("tool-system", "外場｜專員班表／專員個資／專員訂單", [
        Dep("choose", "內勤工作表單", ["台北", "台中"]),
        Dep("config", "office", ["台北", "台中"], label="systems.yaml office → 新年度內勤工作表單"),
    ]),
    Feature("tool-system", "外場｜排班統計表、調薪（專員名冊與時數）", [
        Dep("config", "roster", ["台北", "台中"], label="systems.yaml roster → 新年度名冊"),
        Dep("param", "外場排程系統｜外場排班統計表｜名冊預設年度"),
    ]),
    Feature("tool-system", "外場｜104 週報（台北名冊 104統計副表）", [
        Dep("config", "roster", ["台北"], label="systems.yaml roster → 新年度台北名冊"),
    ]),
    Feature("tool-system", "外場｜專員薪資相關", [
        Dep("config", "salary", ["台北", "台中"], label="systems.yaml salary → 新年度專員薪資相關"),
    ]),

    # ---------------- 共用 ----------------
    Feature("共用", "工作天計算（清潔異動處理日、排程遇假日提前）", [Dep("calendar")]),
    Feature("共用", "各系統執行Log 分頁", [Dep("manual", "1/1 後各系統第一次執行自動建立「{系統}執行Log-{Y}」")]),

    # ---------------- salary-system ----------------
    Feature("salary-system", "期別資料夾（{Y}01-1 建在 {Y}專員承攬服務費／各區）",
            [Dep("generate", "服務分潤表"), Dep("period", "營業額總表", ALL5)]),
    Feature("salary-system", "清潔承攬薪資表（名冊／薪資）", [
        Dep("period", "名冊薪資", ALL5, 0, "名冊薪資第 1 檔（名冊）"),
        Dep("period", "名冊薪資", ["台北", "台中"], 1, "名冊薪資第 2 檔（專員薪資相關）"),
    ]),
    Feature("salary-system", "清潔承攬｜內勤請款（allowance）", [
        Dep("period", "內勤工作表單", TPE_TCH_KH),
        Dep("period", "名冊薪資", TY_HC, 0, "桃竹名冊薪資（allowance）"),
    ]),
    Feature("salary-system", "承攬費 mail／承攬費申報", [Dep("period", "承攬費mail", ALL5)]),
    Feature("salary-system", "金流對帳（營業額總表）", [Dep("period", "營業額總表", ALL5)]),
    Feature("salary-system", "年度工作檔ID_GID總表", [Dep("id_table", "salary-system")]),

    # ---------------- order-system／orders-system（tool-system 有同步副本） ----------------
    Feature("order-system", "清潔異動（memo 清潔異動分頁）", [
        Dep("root", "內勤工作表單", TPE_TCH_KH),
        Dep("root", "服務異動", TY_HC),
    ]),
    Feature("order-system", "ATM 對帳", [
        Dep("root", "內勤工作表單", TPE_TCH_KH),
        Dep("root", "名冊薪資", TY_HC, 1, "名冊薪資第 2 檔（支出明細 ATM）"),
    ]),
    Feature("order-system", "客人備註排程／評價排程／LINE 比對", [Dep("root", "內勤工作表單", TPE_TCH_KH)]),
    Feature("order-system", "週末提醒／會員電話查詢連結", [Dep("root", "內勤工作表單", ["台北"])]),
    Feature("order-system", "大掃除價格期間（發票異動原價）",
            [Dep("manual", "{Y}/12 起的大掃除價格期間需補進 memo_system/invoice_change.py DEEP_CLEAN_PERIODS")]),
    Feature("order-system", "建議下次服務時間",
            [Dep("manual", "沿用同一檔，不隨年度換檔（確認即可）")]),
    Feature("orders-system", "年度工作檔ID_GID總表", [Dep("id_table", "orders-system")]),
]


# ---------------------------------------------------------------------------
# 檢查
# ---------------------------------------------------------------------------
def _row(feature: Feature, area: str, item: str, how: str, status: str, detail: str, todo: str
         ) -> Dict[str, str]:
    return {"系統": feature.system, "功能": feature.name, "地區": area or "共用", "檢查項目": item,
            "找法": how, "結果": status, "新年度檔／說明": detail, "處理方式": todo}


HOW = {"root": "年度根目錄（固定）", "choose": "年度根目錄（依 K 欄模式）", "period": "依期別年度找同名檔",
       "config": "設定 ID 換同名新年度檔", "generate": "生成新年度Log", "param": "參數設定",
       "calendar": "辦公日曆 json", "id_table": "年度工作檔ID_GID總表", "manual": "人工"}


class Checker:
    """把各種檢查需要的外部資料包起來，方便測試替換。"""

    def __init__(self, roots: Optional[year_roots.YearRoots], year: int, *,
                 generate_rows: Sequence[Dict[str, str]] = (),
                 param_rows: Sequence[Dict[str, str]] = (),
                 calendar_days: Optional[int] = None,
                 config_lookup: Optional[Callable[[str, str], Tuple[str, str]]] = None,
                 id_table_lookup: Optional[Callable[[str], Dict[str, str]]] = None):
        self.roots = roots
        self.year = year
        self.generate = {g["功能"]: g for g in generate_rows}
        self.params = {p["項目"]: p for p in param_rows}
        self.calendar_days = calendar_days
        self.config_lookup = config_lookup
        self.id_table_lookup = id_table_lookup
        self._cache: Dict[tuple, Tuple[str, str, str]] = {}

    def fmt(self, text: str) -> str:
        return text.replace("{Y}", str(self.year)).replace("{P}", str(self.year - 1))

    # 年度根目錄：回傳 (rule, 狀態, 檔案ID, 路徑或錯誤)；狀態 none／skip／ok／missing
    def _locate_state(self, category: str, area: str, index: int):
        if self.roots is None:
            return None, "none", "", "讀不到「年度根目錄設定」"
        rule = year_roots.find_rule(self.roots.rules, category, "" if area == "共用" else area)
        if rule is None:
            return None, "none", "", f"「年度根目錄設定」沒有「{category}／{area or '共用'}」這一列"
        key = (rule.row, area, index)
        if key not in self._cache:
            if rule.since_year and self.year < rule.since_year:
                self._cache[key] = ("skip", "", f"適用起年 {rule.since_year}，{self.year} 用原設定")
            elif "依期別" in rule.year_folder:
                self._cache[key] = ("ok", "", "依期別自動建立")
            else:
                try:
                    found, path = year_roots.resolve(self.roots.drive, rule, self.year,
                                                     "" if area == "共用" else area, index)
                    self._cache[key] = ("ok", found, path)
                except Exception as exc:  # 找不到：記下原因
                    self._cache[key] = ("missing", "", str(exc))
        state, found, text = self._cache[key]
        return rule, state, found, text

    def areas_for(self, dep: Dep) -> List[str]:
        if dep.areas is not None:
            return dep.areas
        if self.roots is None:
            return ["共用"]
        rule = next((r for r in self.roots.rules if r.category == dep.target), None)
        if rule is None:
            return ["共用"]
        areas = [a for a in rule.areas if a not in year_roots._ALL_AREAS]
        if areas:
            return areas
        # 「各地區／全區」：逐區檢查；「共用」或空白：只查一次
        return list(ALL5) if set(rule.areas) & {"各地區", "全區"} else ["共用"]

    # ---------------- 各類檢查 ----------------
    def check(self, feature: Feature, dep: Dep) -> List[Dict[str, str]]:
        how = HOW.get(dep.kind, dep.kind)
        if dep.kind in ("root", "choose", "period"):
            return self._check_root(feature, dep, how)
        if dep.kind == "config":
            return self._check_config(feature, dep, how)
        if dep.kind == "generate":
            g = self.generate.get(dep.target)
            if g is None:
                return [_row(feature, "", f"生成新年度「{dep.target}」", how, TODO, "Log 讀不到這個功能",
                             f"執行「生成新年度」→「{dep.target}」")]
            ok = g["狀態"] == "已執行"
            return [_row(feature, "", f"生成新年度「{dep.target}」", how, OK if ok else TODO, g["說明"],
                         "" if ok else f"執行「生成新年度」→「{dep.target}」（先預覽再執行）")]
        if dep.kind == "param":
            p = self.params.get(dep.target)
            if p is None:
                return [_row(feature, "", dep.target, how, TODO, "參數設定找不到這一列", "在「參數設定」補這一列")]
            ok = p["目前值"] == str(self.year)
            return [_row(feature, "", dep.target.split("｜")[-1], how, OK if ok else PENDING,
                         f"目前 {p['目前值'] or '（空白）'}",
                         "" if ok else "1/1 執行「一鍵更新年度參數」")]
        if dep.kind == "calendar":
            days = self.calendar_days
            ok = days is not None and days >= 365
            detail = "讀不到日曆檔" if days is None else f"{self.year} 年 {days} 天"
            return [_row(feature, "", f"{self.year} 辦公日曆", how, OK if ok else TODO, detail,
                         "" if ok else "order-system「Work calendar yearly update」手動執行（年度填新年度），"
                                       "再同步到 tool-system")]
        if dep.kind == "id_table":
            return self._check_id_table(feature, dep, how)
        return [_row(feature, "", self.fmt(dep.target), how, MANUAL, "", "確認後勾「已確認」")]

    def _check_root(self, feature: Feature, dep: Dep, how: str) -> List[Dict[str, str]]:
        rows = []
        item = dep.label or (dep.target + (f"（第 {dep.index + 1} 檔）" if dep.index else ""))
        for area in self.areas_for(dep):
            rule, state, found, text = self._locate_state(dep.target, area, dep.index)
            if state == "none":
                rows.append(_row(feature, area, item, how, TODO, text,
                                 "在主控表「年度根目錄設定」補這個類別／地區"))
                continue
            if state == "skip":
                rows.append(_row(feature, area, item, how, MANUAL, text, "確認原設定 ID 已改成新年度檔"))
                continue
            if state == "missing":
                rows.append(_row(feature, area, item, how, TODO, f"找不到：{text}",
                                 "先跑「生成新年度」對應功能，或檢查「年度根目錄設定」檔名規則"))
                continue
            detail = f"{text}（{found}）" if found else text
            if dep.kind == "choose" and rule.mode != year_roots.MODE_ROOT:
                rows.append(_row(feature, area, item, how, PENDING,
                                 f"{detail}；K 欄目前「{rule.mode}」，仍會用原設定 ID",
                                 f"1/1 後「一鍵切換根目錄」（第 {rule.row} 列），或把原設定 ID 改成新年度檔"))
                continue
            rows.append(_row(feature, area, item, how, OK, detail, ""))
        return rows

    def _check_config(self, feature: Feature, dep: Dep, how: str) -> List[Dict[str, str]]:
        rows = []
        for area in dep.areas or ["台北"]:
            item = dep.label or f"systems.yaml {dep.target}"
            if self.config_lookup is None:
                rows.append(_row(feature, area, item, how, MANUAL, "無法檢查設定檔", "確認新年度檔已建立"))
                continue
            try:
                found, name = self.config_lookup(dep.target, area)
                rows.append(_row(feature, area, item, how, OK, f"{name}（{found}）", ""))
            except Exception as exc:
                rows.append(_row(feature, area, item, how, TODO, str(exc),
                                 "先跑「生成新年度」→「專員表單」／「內勤表單」，確認新年度檔名與舊檔只差年份"))
        return rows

    def _check_id_table(self, feature: Feature, dep: Dep, how: str) -> List[Dict[str, str]]:
        if self.id_table_lookup is None:
            return [_row(feature, "", "年度欄位／K1 參照年度", how, MANUAL, "無法讀取", "")]
        try:
            info = self.id_table_lookup(dep.target)
        except Exception as exc:
            return [_row(feature, "", "年度欄位／K1 參照年度", how, TODO, f"讀取失敗：{exc}",
                         "確認服務帳號有該試算表權限")]
        rows = []
        has_cols = info.get("has_year_columns") == "TRUE"
        rows.append(_row(feature, "", f"{self.year} 年度欄位", how, OK if has_cols else TODO,
                         info.get("columns_detail", ""),
                         "" if has_cols else "「生成新年度」執行後自動新增；沒有請重跑任一生成功能"))
        missing = info.get("missing_ids", "")
        if has_cols:
            rows.append(_row(feature, "", f"{self.year} 新年度 ID 是否齊全", how,
                             OK if not missing else TODO,
                             "全部有新年度 ID" if not missing else f"缺：{missing}",
                             "" if not missing else "對應的生成新年度功能還沒執行，或檔名對不到 Log"))
        k1 = info.get("k1", "")
        ok = k1 == str(self.year)
        rows.append(_row(feature, "", "K1 參照年度", how, OK if ok else PENDING, f"目前 {k1 or '（空白）'}",
                         "" if ok else f"新年度檔都確認後，手動把 K1 改成 {self.year}"))
        return rows

    def run(self, features: Sequence[Feature] = FEATURES) -> List[Dict[str, str]]:
        rows: List[Dict[str, str]] = []
        for feature in features:
            label = Feature(feature.system, self.fmt(feature.name), feature.deps)
            for dep in feature.deps:
                for r in self.check(label, dep):
                    r["檢查項目"] = self.fmt(r["檢查項目"])
                    rows.append(r)
        return rows




# ---------------------------------------------------------------------------
# 外部資料讀取
# ---------------------------------------------------------------------------
def calendar_days(year: int, path: Path = CALENDAR_FILE) -> Optional[int]:
    try:
        days = json.loads(Path(path).read_text(encoding="utf-8")).get("days", {})
    except Exception:
        return None
    return sum(1 for key in days if str(key).startswith(f"{year}-"))


def make_config_lookup(drive, year: int, path: Path = SYSTEMS_YAML) -> Callable[[str, str], Tuple[str, str]]:
    """systems.yaml 外場排程系統 spreadsheet_ids.{key}.{地區} → 新年度同名檔（file_for_year）。"""
    import yaml

    from tools.common.year_files import file_for_year

    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    ids: Dict[str, Dict[str, str]] = {}
    for system in data.get("systems", data if isinstance(data, list) else []):
        if isinstance(system, dict) and "外場" in str(system.get("name", "")):
            for key, by_area in ((system.get("config") or system).get("spreadsheet_ids") or {}).items():
                for area, fid in (by_area or {}).items():
                    ids.setdefault(key, {}).setdefault(area, str(fid))

    def lookup(key: str, area: str) -> Tuple[str, str]:
        configured = ids.get(key, {}).get(area, "")
        if not configured:
            raise FileNotFoundError(f"systems.yaml 沒有 {key}／{area} 的試算表 ID")
        found = file_for_year(drive, configured, year)
        name = drive.files().get(fileId=found, fields="name", supportsAllDrives=True).execute().get("name", "")
        if str(year) not in name:
            raise FileNotFoundError(f"找到的檔「{name}」不是 {year} 年度檔")
        return found, name

    return lookup


def summarize_id_table(values: List[List[str]], k1: str, year: int) -> Dict[str, str]:
    """「年度工作檔ID_GID總表」：第 3 列標題，找「{前一年} ID」「{year} ID」欄，
    列出前一年度有 ID、新年度沒有 ID 的列（以檔名欄顯示）。"""
    header = values[ID_TABLE_HEADER_ROW - 1] if len(values) >= ID_TABLE_HEADER_ROW else []

    def find(prefix: str) -> Optional[int]:
        return next((i for i, h in enumerate(header) if str(h).startswith(prefix)), None)

    new_id, prev_id, prev_name = find(f"{year} ID"), find(f"{year - 1} ID"), find(f"{year - 1} 檔")
    info = {"k1": str(k1 or "").strip(), "has_year_columns": "TRUE" if new_id is not None else "FALSE",
            "columns_detail": f"已有 {year} 年度欄位" if new_id is not None else f"沒有 {year} 年度欄位"}
    if new_id is None or prev_id is None:
        return info
    cell = lambda row, i: str(row[i]).strip() if i is not None and i < len(row) else ""  # noqa: E731
    missing = []
    for row in values[ID_TABLE_HEADER_ROW:]:
        if cell(row, prev_id) and not cell(row, new_id):
            missing.append(cell(row, prev_name) or cell(row, prev_id))
    info["missing_ids"] = "、".join(missing[:15]) + (f" 等 {len(missing)} 個" if len(missing) > 15 else "")
    return info


def make_id_table_lookup(sheets, year: int) -> Callable[[str], Dict[str, str]]:
    def lookup(system: str) -> Dict[str, str]:
        sid = ID_TABLES[system]
        res = sheets.spreadsheets().values().batchGet(
            spreadsheetId=sid, ranges=[f"'{ID_TABLE_SHEET}'!K1", f"'{ID_TABLE_SHEET}'!A1:ZZ"]
        ).execute().get("valueRanges", [])
        k1 = ((res[0].get("values") or [[""]])[0] or [""])[0] if res else ""
        values = res[1].get("values", []) if len(res) > 1 else []
        return summarize_id_table(values, k1, year)

    return lookup


# ---------------------------------------------------------------------------
# 寫入主控表
# ---------------------------------------------------------------------------
def _key(row: Sequence[str]) -> str:
    return "｜".join(str(row[i]).strip() if i < len(row) else "" for i in range(4))


def merge_existing(rows: List[Dict[str, str]], existing: List[List[str]], stamp: str) -> List[List[object]]:
    """新結果 + 舊表的「已確認」「備註」（以 系統｜功能｜地區｜檢查項目 對應）。
    需處理排前面；同狀態維持登記順序。"""
    kept = {_key(r): (r[CONFIRM_COL] if CONFIRM_COL < len(r) else "",
                      r[NOTE_COL] if NOTE_COL < len(r) else "") for r in existing[1:]}
    ordered = sorted(enumerate(rows), key=lambda x: (STATUS_ORDER.get(x[1]["結果"], 9), x[0]))
    out: List[List[object]] = [HEADERS]
    for _, r in ordered:
        values = [r.get(h, "") for h in HEADERS[:CONFIRM_COL]]
        confirm, note = kept.get(_key(values), ("", ""))
        out.append(values + [str(confirm).upper() == "TRUE", note, stamp])
    return out


def write_sheet(sheets, spreadsheet_id: str, year: int, rows: List[Dict[str, str]]) -> str:
    title = SHEET_TITLE.format(year=year)
    meta = sheets.spreadsheets().get(spreadsheetId=spreadsheet_id,
                                     fields="sheets.properties(sheetId,title)").execute()
    props = next((s["properties"] for s in meta.get("sheets", []) if s["properties"]["title"] == title), None)
    existing: List[List[str]] = []
    if props is None:
        reply = sheets.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": [
            {"addSheet": {"properties": {"title": title, "gridProperties": {"frozenRowCount": 1}}}}]}).execute()
        sheet_id = reply["replies"][0]["addSheet"]["properties"]["sheetId"]
    else:
        sheet_id = props["sheetId"]
        existing = sheets.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id, range=f"'{title}'!A1:K").execute().get("values", [])

    stamp = datetime.now(TZ).strftime("%Y/%m/%d %H:%M")
    table = merge_existing(rows, existing, stamp)
    sheets.spreadsheets().values().clear(spreadsheetId=spreadsheet_id, range=f"'{title}'!A1:K").execute()
    sheets.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id, range=f"'{title}'!A1", valueInputOption="RAW",
        body={"values": table}).execute()

    n = len(table)
    status_col = HEADERS.index("結果")
    colors = {TODO: (0.98, 0.80, 0.80), PENDING: (1.0, 0.93, 0.75), MANUAL: (0.90, 0.90, 0.98),
              OK: (0.85, 0.94, 0.85)}
    requests = [
        {"setDataValidation": {"range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": max(n, 2),
                                         "startColumnIndex": CONFIRM_COL, "endColumnIndex": CONFIRM_COL + 1},
                               "rule": {"condition": {"type": "BOOLEAN"}}}},
        {"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                        "fields": "userEnteredFormat.textFormat.bold"}},
        {"updateSheetProperties": {"properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}},
                                   "fields": "gridProperties.frozenRowCount"}},
    ]
    # 結果欄底色（每次重設：先清掉舊規則再加）
    meta = sheets.spreadsheets().get(spreadsheetId=spreadsheet_id,
                                     fields="sheets(properties.sheetId,conditionalFormats)").execute()
    current = next((s for s in meta.get("sheets", []) if s["properties"]["sheetId"] == sheet_id), {})
    for _ in current.get("conditionalFormats", []) or []:
        requests.append({"deleteConditionalFormatRule": {"sheetId": sheet_id, "index": 0}})
    for status, (r, g, b) in colors.items():
        requests.append({"addConditionalFormatRule": {"rule": {
            "ranges": [{"sheetId": sheet_id, "startRowIndex": 1, "startColumnIndex": status_col,
                        "endColumnIndex": status_col + 1}],
            "booleanRule": {"condition": {"type": "TEXT_EQ", "values": [{"userEnteredValue": status}]},
                            "format": {"backgroundColor": {"red": r, "green": g, "blue": b}}}}, "index": 0}})
    sheets.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": requests}).execute()
    return title


def summary(rows: List[Dict[str, str]], year: int, title: str = "") -> str:
    count = {s: sum(1 for r in rows if r["結果"] == s) for s in (OK, TODO, PENDING, MANUAL)}
    by_system: Dict[str, int] = {}
    for r in rows:
        if r["結果"] == TODO:
            by_system[r["系統"]] = by_system.get(r["系統"], 0) + 1
    detail = "、".join(f"{k} {v}" for k, v in by_system.items())
    return (f"{year} 新年度功能盤點：共 {len(rows)} 項｜OK {count[OK]}、需處理 {count[TODO]}"
            + (f"（{detail}）" if detail else "")
            + f"、待切換 {count[PENDING]}、人工確認 {count[MANUAL]}"
            + (f"；明細寫入主控表「{title}」" if title else ""))


def run(sheets, spreadsheet_id: str, roots: Optional[year_roots.YearRoots], year: int,
        generate_functions: Sequence[str], drive=None, log=print, write: bool = True
        ) -> Tuple[str, List[Dict[str, str]]]:
    """整合：讀生成新年度Log、參數設定、辦公日曆、ID 總表，逐一檢查並寫入盤點分頁。"""
    from tools.annual_rollover import new_year_console as nyc

    generate_rows = nyc.generate_status(
        nyc._read(sheets, spreadsheet_id, f"'{nyc.GENERATE_LOG_SHEET}'!A1:H"), year, list(generate_functions))
    param_rows = nyc.year_param_rows(nyc._read(sheets, spreadsheet_id, f"'{nyc.PARAM_SHEET}'!A1:E"))
    config_lookup = None
    if drive is not None:
        try:
            config_lookup = make_config_lookup(drive, year)
        except Exception as exc:
            log(f"⚠ 讀取 systems.yaml 失敗，外場設定檔改列人工確認：{exc}")
    checker = Checker(roots, year, generate_rows=generate_rows, param_rows=param_rows,
                      calendar_days=calendar_days(year), config_lookup=config_lookup,
                      id_table_lookup=make_id_table_lookup(sheets, year))
    rows = checker.run()
    title = ""
    if write:
        try:
            title = write_sheet(sheets, spreadsheet_id, year, rows)
        except Exception as exc:  # 寫不進去仍回傳結果
            log(f"⚠ 寫入「{SHEET_TITLE.format(year=year)}」失敗：{exc}")
    return summary(rows, year, title), rows
