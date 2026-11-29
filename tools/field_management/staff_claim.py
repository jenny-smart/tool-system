from __future__ import annotations

# ============================================================
# tools/field_management/staff_claim.py
#
# 從「檸檬專員作業系統」台北／台中 GAS 的「請款設定」選單移植而來
# （批次設定 AD/AE/AF/AG/AJ 欄、檢查專員資料對照），規格見
# docs/field-claim-gas.md。
#
# 試算表：「財務帳務設定」登記表的「清潔異動設定／地區」那一列的試算表ID
#（台北／台中內勤工作表單）；請款分頁依名稱找「專員請款」（不用 GID），
# 地址對照用同一份試算表的「專員個人資料」分頁。
#
# 與原 GAS 的差異：
#   - 選定列範圍執行時，AJ 給付期別必填，範圍內每列有資料的列都寫入。
#   - 車馬費且 N=案場到案場 時，AN 請款備註帶兩位顧客：MM/DD + E + "-" + O + 請款項目 + "-"。
#   - AD/AE 在「專員個人資料」查不到地址時，改到檸檬後台「訂單管理」用電話（再用姓名）＋服務日期查訂單地址；
#     兩邊都查不到才保留原值，並在儲存格備註寫明查不到的原因，不再退回「只比日期」或寫入 D+E+F 文字。
#   - N 欄沒有跨區類型的列不改 AF/AG。
#   - 整段讀取，只寫有變動的儲存格。
# ============================================================

import re
from typing import Any, Callable, Optional
from urllib.parse import quote

from tools.bank_statement.internal_payment_registry import (
    CLEANING_CHANGE_TYPE,
    REGISTRY_SHEET_NAME,
    find_registry_row,
)
from tools.common.config_loader import get_sheets_service

CLAIM_SHEET_TITLE = "專員請款"
STAFF_SHEET_TITLE = "專員個人資料"
SUPPORTED_AREAS = ("台北", "台中")

# 台北叫「跨區車馬費」，台中叫「車馬費」
TRAVEL_CLAIM_TYPES = {"跨區車馬費", "車馬費"}
SITE_TO_SITE = "案場到案場"

CLAIM_HEADERS = {
    "date": "服務日期",          # D
    "customer": "顧客姓名",      # E
    "phone": "顧客電話",         # F
    "claim_type": "請款項目",    # G
    "sub_item": "請款子項目",    # H
    "trip_type": "跨區類型",     # N
    "customer2": "第二位顧客姓名",  # O
    "phone2": "第二位顧客電話",     # P
    "staff_addr": "專員地址",    # AC
    "addr1": "顧客地址1",        # AD
    "addr2": "顧客地址2",        # AE
    "area_pair": "實際跨區1",    # AF
    "map_link": "實際跨區2",     # AG
    "period": "給付期別",        # AJ
    "remark": "請款備註",        # AN
}

# GAS 送出時會算、但可能漏算的欄位：空白時由這裡補（已有值不動）
AUTO_FILL_HEADERS = {
    "staff_name": "專員姓名",          # C
    "start_area": "跨區開始區域",      # I
    "end_area": "跨區結束區域",        # J
    "transport": "交通方式",           # K
    "distance": "距離站數",            # L
    "metro": "捷運起迄站",             # M
    "cancel_time": "客戶取消時間",     # R
    "cancel_hours": "取消時數",        # S
    "redo_hours": "補做時數",          # T
    "sup_cancel_time": "主管取消時間",  # Y
    "sup_cancel_hours": "主管取消時數", # Z
    "check1": "檢查跨區1",             # AH
    "check2": "檢查跨區2",             # AI
    "staff_dup": "專員姓名_重複",      # AK
    "item_display": "請款項目_顯示",   # AL
    "subsidy": "規範補貼",             # AM
}

STAFF_HEADERS = {
    "date": "服務日期",
    "customer": "客戶姓名",
    "phone": "聯絡電話",
    "address": "客戶地址",
}

PERIOD_PATTERN = re.compile(r"^\d{6}-\d+$")

# 地址需以「縣市＋鄉鎮市區」開頭，例如 台北市中正區、新北市三重區；
# 「台北中正區」（少「市」）或「2026/05/04 王小明 0912…」（舊 GAS 查不到地址時的文字）都算少字。
CITY_PATTERN = (
    "(?:[台臺]北市|新北市|桃園市|[台臺]中市|[台臺]南市|高雄市|基隆市|新竹市|嘉義市|"
    "新竹縣|苗栗縣|彰化縣|南投縣|雲林縣|嘉義縣|屏東縣|宜蘭縣|花蓮縣|[台臺]東縣|澎湖縣|金門縣|連江縣)"
)
ADDRESS_PATTERN = re.compile(rf"^{CITY_PATTERN}[\u4e00-\u9fff]{{1,4}}?[區鄉鎮市]")

# 檢查出的問題：每種一個底色，原因寫在儲存格備註（以 ⚠️ 開頭）
ISSUE_TYPES = {
    "short_addr": ("#F4CCCC", "地址少字或格式不完整（應以縣市＋區開頭）"),
    "no_addr": ("#D9D2E9", "查無地址，請手動補上"),
    "unverified_addr": ("#CFE2F3", "查無訂單地址，保留原地址，請確認"),
    "backend_addr": ("#D9EAD3", "地址取自檸檬後台訂單"),
    "map": ("#FCE5CD", "無法產生地圖連結"),
    "same_customer": ("#FFF2CC", "第二位顧客與顧客相同，請確認"),
    "duplicate": ("#E6B8AF", "重複請款（專員＋請款備註＋審核補貼相同）"),
}
ISSUE_NOTE_PREFIX = "⚠️"


# ---------------------------------------------------------------- 小工具

def column_letter(index: int) -> str:
    """0-based 欄位 index → A1 欄位字母。"""
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def normalize_date(value: Any) -> str:
    """2026/1/2、2026-01-02、2026/01/02 12:00 → 2026/01/02；無法辨識就原樣回傳。"""
    text = str(value or "").strip()
    match = re.match(r"^(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})", text)
    if not match:
        return text
    year, month, day = match.groups()
    return f"{year}/{int(month):02d}/{int(day):02d}"


def normalize_phone(value: Any) -> str:
    """只留數字並去掉開頭 0（試算表常把 0912… 存成數字 912…）。"""
    return re.sub(r"\D", "", str(value or "")).lstrip("0")


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _header_index(headers: list[str], name: str, sheet_title: str) -> int:
    cleaned = [_clean(h) for h in headers]
    if name not in cleaned:
        raise RuntimeError(f"「{sheet_title}」第 1 列找不到「{name}」欄")
    return cleaned.index(name)


# ---------------------------------------------------------------- 計算規則

def address_is_complete(address: Any) -> bool:
    return bool(ADDRESS_PATTERN.match(re.sub(r"\s+", "", _clean(address))))


def _hex_to_rgb(color: str) -> dict[str, float]:
    color = color.lstrip("#")
    return {k: int(color[i:i + 2], 16) / 255 for k, i in (("red", 0), ("green", 2), ("blue", 4))}


def trip_endpoints(trip_type: str, staff_addr: str, addr1: str, addr2: str) -> Optional[tuple[str, str]]:
    """依跨區類型決定起訖地址；未知類型回傳 None。"""
    trip_type = _clean(trip_type)
    if trip_type == "家到案場":
        return staff_addr, addr1
    if trip_type == "案場到家":
        return addr1, staff_addr
    if trip_type == SITE_TO_SITE:
        return addr1, addr2
    return None


def build_area_pair(trip_type: str, staff_addr: str, addr1: str, addr2: str) -> str:
    """AF 實際跨區1：起訖地址去空白後各取前 6 字，格式「起-訖」。"""
    endpoints = trip_endpoints(trip_type, staff_addr, addr1, addr2)
    if not endpoints:
        return ""
    start, end = (re.sub(r"\s+", "", _clean(a))[:6] for a in endpoints)
    if not start or not end:
        return ""
    return f"{start}-{end}"


def build_map_link(trip_type: str, staff_addr: str, addr1: str, addr2: str) -> str:
    """AG 實際跨區2：Google Maps 導航連結。"""
    if not _clean(trip_type):
        return "❌ 缺少跨區類型"
    endpoints = trip_endpoints(trip_type, staff_addr, addr1, addr2)
    if not endpoints:
        return "❌ 未知跨區類型"
    start, end = (_clean(a) for a in endpoints)
    if not start or not end:
        return "❌ 地址不完整"
    if start == end:
        return "📍 起點終點相同"
    # 與 GAS encodeURIComponent 相同：保留 -_.!~*'() 不編碼
    safe = "-_.!~*'()"
    return f"https://www.google.com/maps/dir/{quote(start, safe=safe)}/{quote(end, safe=safe)}"


def build_check_zone1(start_area: Any, end_area: Any) -> str:
    """AH 檢查跨區1：跨區開始區域-跨區結束區域。"""
    start_area, end_area = _clean(start_area), _clean(end_area)
    return f"{start_area}-{end_area}" if start_area and end_area else ""


def build_check_zone2(transport: Any, distance: Any, metro: Any) -> str:
    """AI 檢查跨區2：騎車-距離；捷運-站數-起迄站。"""
    transport, distance, metro = _clean(transport), _clean(distance), _clean(metro)
    if not transport or not distance:
        return ""
    if transport == "騎車":
        return f"騎車-{distance}"
    if transport == "捷運":
        return f"捷運-{distance}-{metro}" if metro else f"捷運-{distance}"
    return ""


def claim_item_display(claim_type: Any, sub_item: Any) -> str:
    """AL 請款項目_顯示：主管專用時用子項目。"""
    claim_type, sub_item = _clean(claim_type), _clean(sub_item)
    return sub_item if claim_type == "主管專用" and sub_item else claim_type


def _cancel_hours(value: Any) -> float:
    """取消時數：純數字直接用；「2人3小時」這類取「小時」前的數字（3）。"""
    text = _clean(value)
    m = re.search(r"(\d+(?:\.\d+)?)\s*小時", text) or re.search(r"\d+(?:\.\d+)?", text)
    return float(m.group(1) if m.lastindex else m.group(0)) if m else 0.0


def standard_subsidy(claim_type: Any, sub_item: Any, cancel_time: Any, cancel_hours: Any, redo_hours: Any) -> Any:
    """AM 規範補貼，與 GAS calculateStandardSubsidy 相同；無規則時回傳空字串。"""
    item = claim_item_display(claim_type, sub_item)
    if item in ("取消車馬費", "客戶取消車馬費"):
        if _clean(cancel_time) == "前一天":
            return 100
        hours = _cancel_hours(cancel_hours)
        amount = 100 * hours  # 當天取消：100 × 時數（2人3小時 → 100 × 3）
        return int(amount) if amount == int(amount) else amount
    if item == "跨區車馬費":  # 台北
        return 200
    if item in ("車馬費", "現場收取車馬費", "大型器材車馬費"):  # 台中「車馬費」100
        return 100
    if item in ("病假代班費", "延長服務代班費", "延長代班費"):
        return 300
    if item in ("客訴補做", "補做"):
        try:
            hours = float(_clean(redo_hours) or 0)
        except ValueError:
            hours = 0
        if hours > 0:
            return f"時薪 × {int(hours) if hours == int(hours) else hours}小時"
        return "時薪計算"
    if item == "工具組運費":
        return 150
    if item == "推薦獎金":
        return "依公司規定"
    return ""


def build_claim_remark(service_date: Any, customer: str, claim_type: str,
                       sub_item: str = "", trip_type: str = "", customer2: str = "") -> str:
    """AN 請款備註：MM/DD + 顧客姓名 + 請款項目 + "-"。

    車馬費且跨區類型為案場到案場時，帶兩位顧客：MM/DD + E + "-" + O + 請款項目 + "-"。
    主管專用時請款項目改用子項目。
    """
    parts = []
    match = re.match(r"^\d{4}[/\-.](\d{1,2})[/\-.](\d{1,2})", _clean(service_date))
    if match:
        parts.append(f"{int(match.group(1)):02d}/{int(match.group(2)):02d}")

    customer = _clean(customer)
    customer2 = _clean(customer2)
    claim_type = _clean(claim_type)
    if claim_type in TRAVEL_CLAIM_TYPES and _clean(trip_type) == SITE_TO_SITE and customer2:
        parts.append(f"{customer}-{customer2}" if customer else customer2)
    elif customer:
        parts.append(customer)

    item = _clean(sub_item) if claim_type == "主管專用" and _clean(sub_item) else claim_type
    if item:
        parts.append(item)
    return "".join(parts) + "-" if parts else ""


class AddressBook:
    """「專員個人資料」G～N 的訂單資料：服務日期＋客戶姓名＋聯絡電話 → 客戶地址。"""

    def __init__(self, rows: list[list[Any]]):
        if not rows:
            raise RuntimeError(f"「{STAFF_SHEET_TITLE}」沒有資料")
        headers = rows[0]
        idx = {key: _header_index(headers, name, STAFF_SHEET_TITLE) for key, name in STAFF_HEADERS.items()}
        self.exact: dict[tuple[str, str, str], str] = {}
        self.by_name: dict[tuple[str, str], str] = {}
        self.by_phone: dict[tuple[str, str], str] = {}
        self.staff_addresses: dict[str, str] = {}
        self.dates: set[str] = set()
        self.count = 0
        cleaned = [_clean(h) for h in headers]
        if "專員姓名" in cleaned and "地址" in cleaned:
            ni, ai = cleaned.index("專員姓名"), cleaned.index("地址")
            for row in rows[1:]:
                name = _clean(row[ni]) if ni < len(row) else ""
                addr = _clean(row[ai]) if ai < len(row) else ""
                if name and addr:
                    self.staff_addresses.setdefault(name, addr)
        for row in rows[1:]:
            def cell(key: str) -> str:
                i = idx[key]
                return _clean(row[i]) if i < len(row) else ""

            date, name, phone, address = (
                normalize_date(cell("date")), cell("customer"), normalize_phone(cell("phone")), cell("address"),
            )
            if not date or not address or not (name or phone):
                continue
            self.count += 1
            self.dates.add(date)
            self.exact.setdefault((date, name, phone), address)
            if name:
                self.by_name.setdefault((date, name), address)
            if phone:
                self.by_phone.setdefault((date, phone), address)

    def lookup(self, service_date: Any, name: Any, phone: Any) -> str:
        """依序比對：日期＋姓名＋電話 → 日期＋姓名 → 日期＋電話；都不符回傳空字串。"""
        date, name, phone = normalize_date(service_date), _clean(name), normalize_phone(phone)
        if not date:
            return ""
        return (
            self.exact.get((date, name, phone))
            or (self.by_name.get((date, name)) if name else "")
            or (self.by_phone.get((date, phone)) if phone else "")
            or ""
        )

    def miss_reason(self, service_date: Any, name: Any, phone: Any) -> str:
        """lookup 查不到時的原因（寫進儲存格備註）。"""
        date = normalize_date(service_date)
        if not re.match(r"^\d{4}/\d{2}/\d{2}$", date):
            return "服務日期空白或格式錯誤"
        if self.dates and date not in self.dates:
            return f"「{STAFF_SHEET_TITLE}」沒有 {date} 的訂單（只有 {min(self.dates)}～{max(self.dates)}）"
        return f"「{STAFF_SHEET_TITLE}」{date} 沒有 {_who(name, phone)} 的訂單"


def _who(name: Any, phone: Any) -> str:
    phone = normalize_phone(phone)
    return "／".join(part for part in (_clean(name), f"0{phone}" if phone else "") if part) or "（姓名電話空白）"


class BackendAddressLookup:
    """「專員個人資料」查不到時，到檸檬後台「訂單管理」查同一服務日期的訂單地址。

    先用電話＋服務日期查，查不到再用姓名＋服務日期查；都查不到時再用電話查全部訂單，
    把同電話其他訂單的服務日寫進原因（常見是請款單日期填錯）。
    回傳 (地址, 說明)：查到時說明是訂單編號，查不到時說明是原因。
    帳密或連線失敗時不再逐列重試，之後每列都回傳同一個失敗原因。
    """

    def __init__(self, area: str, client: Any = None):
        self.area = area
        self.client = client
        self.error = ""
        self.cache: dict[tuple[str, str, str], tuple[str, str]] = {}

    def _client(self):
        if self.client is None:
            from tools.lemon_backend.client import BackendClient
            self.client = BackendClient(self.area)
        return self.client

    def _search(self, **params) -> list[Any]:
        from tools.lemon_backend.orders import parse_purchase_list_page, purchase_params
        response = self._client().get_purchase_page(purchase_params(**params))
        return parse_purchase_list_page(response.text, getattr(self._client().session, "base_url", ""))

    def lookup(self, service_date: Any, name: Any, phone: Any) -> tuple[str, str]:
        date, name, digits = normalize_date(service_date), _clean(name), normalize_phone(phone)
        if not re.match(r"^\d{4}/\d{2}/\d{2}$", date):
            return "", "服務日期空白或格式錯誤，無法查檸檬後台"
        if self.error:
            return "", self.error
        key = (date, name, digits)
        if key not in self.cache:
            try:
                self.cache[key] = self._lookup(date, name, digits)
            except Exception as exc:
                self.error = f"檸檬後台查詢失敗：{exc}"
                return "", self.error
        return self.cache[key]

    def _lookup(self, date: str, name: str, digits: str) -> tuple[str, str]:
        day = date.replace("/", "-")
        phone = f"0{digits}" if digits else ""

        def on_date(orders: list[Any]) -> list[Any]:
            return [o for o in orders if normalize_date(o.service_date) == date and _clean(o.address)]

        candidates = on_date(self._search(phone=phone, clean_date_s=day, clean_date_e=day)) if phone else []
        if not candidates and name:
            candidates = on_date(self._search(name=name, clean_date_s=day, clean_date_e=day))
        if candidates:
            order = next((o for o in candidates if _clean(o.customer_name) == name), candidates[0])
            return _clean(order.address), f"檸檬後台訂單 {order.order_no}（{date}）"

        reason = f"檸檬後台 {date} 查無 {_who(name, digits)} 的訂單"
        if phone:
            others = sorted({normalize_date(o.service_date) for o in self._search(phone=phone)
                             if normalize_date(o.service_date)}, reverse=True)
            if others:
                reason += f"；同電話訂單服務日：{'、'.join(others[:5])}（請確認服務日期）"
            else:
                reason += "；後台也沒有這支電話的訂單（請確認電話）"
        return "", reason


# ---------------------------------------------------------------- 試算表存取

def resolve_spreadsheet_id(area: str) -> str:
    if area not in SUPPORTED_AREAS:
        raise ValueError(f"專員請款目前只支援：{'、'.join(SUPPORTED_AREAS)}")
    record = find_registry_row(CLEANING_CHANGE_TYPE, area)
    spreadsheet_id = _clean(record.get("試算表ID"))
    if not spreadsheet_id:
        raise RuntimeError(f"「{REGISTRY_SHEET_NAME}」{CLEANING_CHANGE_TYPE}／{area} 缺少試算表ID")
    return spreadsheet_id


def resolve_claim_sheet(service, spreadsheet_id: str, area: str, gid: Optional[int] = None) -> tuple[str, int]:
    """依名稱找「專員請款」分頁，回傳 (標題, GID)；指定 gid 時改找該 GID（換年 GID 會變，預設不用）。"""
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id, fields="sheets.properties").execute()
    for sheet in meta.get("sheets", []):
        props = sheet.get("properties", {})
        if (props.get("sheetId") == int(gid)) if gid is not None else (props.get("title") == CLAIM_SHEET_TITLE):
            return str(props.get("title", "")), int(props.get("sheetId"))
    target = f"GID={gid}" if gid is not None else f"「{CLAIM_SHEET_TITLE}」"
    raise RuntimeError(f"{area}試算表找不到 {target} 的{CLAIM_SHEET_TITLE}分頁")


def _read(service, spreadsheet_id: str, a1_range: str) -> list[list[Any]]:
    res = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id, range=a1_range, valueRenderOption="FORMATTED_VALUE",
    ).execute()
    return res.get("values", [])


def plan_claim_updates(claim_header: list[Any], claim_rows: list[list[Any]], start_row: int,
                       period: str, address_book: AddressBook,
                       backend: Optional[BackendAddressLookup] = None) -> dict[str, Any]:
    """計算要寫回的儲存格（不碰試算表，方便測試）。

    claim_rows 對應試算表第 start_row 列起的資料。
    backend：「專員個人資料」查不到地址時改查檸檬後台（None＝不查）。
    回傳 {"updates": [(A1, value)], "missing_addr1": [...], "missing_addr2": [...], "rows": n}
    """
    idx = {key: _header_index(claim_header, name, CLAIM_SHEET_TITLE) for key, name in CLAIM_HEADERS.items()}
    cleaned_header = [_clean(h) for h in claim_header]
    for key, name in AUTO_FILL_HEADERS.items():
        if name in cleaned_header:  # 舊表少欄位就略過，不報錯
            idx[key] = cleaned_header.index(name)
    updates: list[tuple[str, str]] = []
    missing_addr1: list[int] = []
    missing_addr2: list[int] = []
    counts = {"addr1": 0, "addr2": 0, "area_pair": 0, "map_link": 0, "period": 0, "remark": 0,
              "staff_addr": 0, "check1": 0, "check2": 0, "staff_dup": 0, "item_display": 0, "subsidy": 0}
    issues: list[dict[str, Any]] = []
    backend_rows: dict[str, list[int]] = {}
    data_rows: list[int] = []
    map_links: dict[int, str] = {}

    for offset, row in enumerate(claim_rows):
        row_no = start_row + offset

        def get(key: str) -> str:
            i = idx.get(key)
            return _clean(row[i]) if i is not None and i < len(row) else ""

        def fill_blank(key: str, value: Any) -> None:
            """GAS 漏算的欄位：原本空白才補。"""
            if key in idx and not get(key) and value not in ("", None):
                updates.append((f"{column_letter(idx[key])}{row_no}", value))
                counts[key] += 1

        def put(key: str, value: str) -> None:
            if value != get(key):
                updates.append((f"{column_letter(idx[key])}{row_no}", value))
                counts[key] += 1

        def flag(key: str, issue_type: str, detail: str = "") -> None:
            issues.append({"row": row_no, "col": idx[key], "key": key, "type": issue_type, "detail": detail})

        def check_address(key: str, value: str, required: bool, label: str) -> None:
            if value and not address_is_complete(value):
                flag(key, "short_addr", f"{label}：{value}")
            elif key in miss_reasons:
                # 專員個人資料、檸檬後台都查不到：寫明原因（有原值時保留原值）
                flag(key, "unverified_addr" if value else "no_addr", miss_reasons[key])
            elif not value and required:
                flag(key, "no_addr", label)

        def find_address(key: str, name: str, phone: str, missing: list[int]) -> str:
            """先查「專員個人資料」，查不到再查檸檬後台；都查不到保留原值並記下原因。"""
            address = address_book.lookup(get("date"), name, phone)
            if address:
                put(key, address)
                return address
            reason = address_book.miss_reason(get("date"), name, phone)
            if backend is not None:
                address, detail = backend.lookup(get("date"), name, phone)
                if address:
                    original = get(key)
                    put(key, address)
                    note = f"「{STAFF_SHEET_TITLE}」查無，改用{detail}"
                    if original and original != address:
                        note += f"；原值：{original}"
                    flag(key, "backend_addr", note)
                    backend_rows.setdefault(key, []).append(row_no)
                    return address
                reason += f"；{detail}"
            else:
                reason += "；未查檸檬後台"
            miss_reasons[key] = reason
            missing.append(row_no)
            return get(key)

        # 空白列（沒有服務日期也沒有顧客）整列不動，避免範圍選太大時把期別寫進空列
        if not get("date") and not get("customer"):
            continue

        data_rows.append(row_no)
        miss_reasons: dict[str, str] = {}

        # AJ 給付期別：範圍內每列都寫
        put("period", period)

        # AH/AI/AK/AL/AM：GAS 送出時應該算好，漏算（空白）才補
        fill_blank("check1", build_check_zone1(get("start_area"), get("end_area")))
        fill_blank("check2", build_check_zone2(get("transport"), get("distance"), get("metro")))
        fill_blank("staff_dup", get("staff_name"))
        fill_blank("item_display", claim_item_display(get("claim_type"), get("sub_item")))
        fill_blank("subsidy", standard_subsidy(
            get("claim_type"), get("sub_item"),
            get("cancel_time") or get("sup_cancel_time"),
            get("cancel_hours") or get("sup_cancel_hours"),
            get("redo_hours"),
        ))

        # AC 專員地址：空白時用「專員個人資料」專員姓名 → 地址
        staff_addr = get("staff_addr")
        if not staff_addr:
            staff_addr = address_book.staff_addresses.get(get("staff_name"), "")
            fill_blank("staff_addr", staff_addr)

        # AD 顧客地址1
        addr1 = find_address("addr1", get("customer"), get("phone"), missing_addr1)

        # AE 顧客地址2：O、P 都空就清空
        if get("customer2") or get("phone2"):
            addr2 = find_address("addr2", get("customer2"), get("phone2"), missing_addr2)
        else:
            addr2 = ""
            put("addr2", "")

        # AF / AG：有跨區類型才處理
        trip_type = get("trip_type")
        if trip_type:
            put("area_pair", build_area_pair(trip_type, staff_addr, addr1, addr2))
            map_link = build_map_link(trip_type, staff_addr, addr1, addr2)
            put("map_link", map_link)
            if map_link.startswith("https://"):
                map_links[row_no] = map_link
            if not map_link.startswith("https://"):
                flag("map_link", "map", map_link)

        # 地址檢查：有跨區類型時，用得到的地址空白也算問題
        check_address("staff_addr", staff_addr, trip_type in ("家到案場", "案場到家"), "專員地址")
        check_address("addr1", addr1, bool(trip_type), "顧客地址1")
        check_address("addr2", addr2, bool(get("customer2") or get("phone2")), "顧客地址2")

        # AN 請款備註：車馬費案場到案場一律重算（帶兩位顧客）；其他列只補空白
        is_site_to_site = get("claim_type") in TRAVEL_CLAIM_TYPES and trip_type == SITE_TO_SITE
        if is_site_to_site or not get("remark"):
            put("remark", build_claim_remark(
                get("date"), get("customer"), get("claim_type"), get("sub_item"), trip_type, get("customer2"),
            ))
        if is_site_to_site and get("customer2") and get("customer2") == get("customer"):
            flag("remark", "same_customer", get("customer2"))

    return {
        "updates": updates,
        "missing_addr1": missing_addr1,
        "missing_addr2": missing_addr2,
        "backend_rows": backend_rows,
        "issues": issues,
        "data_rows": data_rows,
        "map_links": map_links,
        # 會標記問題的欄位（AC/AD/AE/AG/AN），清舊標記時只看這幾欄
        "checked_cols": sorted(idx[k] for k in ("staff_addr", "addr1", "addr2", "map_link", "remark")),
        "counts": counts,
        "rows": len(claim_rows),
    }


def run_claim_batch(area: str, start_row: int, end_row: int, period: str,
                    service=None, on_progress: Optional[Callable[[str], None]] = None,
                    claim_gid: Optional[int] = None,
                    backend: Optional[BackendAddressLookup] = None) -> dict[str, Any]:
    """批次設定專員請款第 start_row～end_row 列的 AD/AE/AF/AG/AJ/AN 欄。

    backend 沒給時用該地區的檸檬後台帳號（只有查不到地址的列才會登入查詢）。"""
    log = on_progress or (lambda msg: None)
    period = _clean(period)
    if not PERIOD_PATTERN.match(period):
        raise ValueError("請輸入給付期別，格式：YYYYMM-期數（例如 202601-1）")
    start_row, end_row = int(start_row), int(end_row)
    if start_row < 2 or end_row < start_row:
        raise ValueError("列數範圍錯誤：起始列需 ≥ 2，結束列需 ≥ 起始列")

    service = service or get_sheets_service()
    spreadsheet_id = resolve_spreadsheet_id(area)
    claim_title, sheet_gid = resolve_claim_sheet(service, spreadsheet_id, area, claim_gid)

    claim_header_rows = _read(service, spreadsheet_id, f"'{claim_title}'!1:1")
    if not claim_header_rows:
        raise RuntimeError(f"「{claim_title}」第 1 列沒有表頭")
    claim_header = claim_header_rows[0]
    last_col = column_letter(len(claim_header) - 1)
    claim_rows = _read(service, spreadsheet_id, f"'{claim_title}'!A{start_row}:{last_col}{end_row}")
    claim_rows += [[] for _ in range(end_row - start_row + 1 - len(claim_rows))]

    staff_rows = _read(service, spreadsheet_id, f"'{STAFF_SHEET_TITLE}'!A:Z")
    address_book = AddressBook(staff_rows)
    log(f"{area}｜{claim_title} 第 {start_row}～{end_row} 列")
    log(describe_columns(claim_header, staff_rows, address_book))

    backend = backend if backend is not None else BackendAddressLookup(area)
    plan = plan_claim_updates(claim_header, claim_rows, start_row, period, address_book, backend)
    updates = plan["updates"]
    if updates:
        service.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={
                "valueInputOption": "RAW",
                "data": [{"range": f"'{claim_title}'!{a1}", "values": [[v]]} for a1, v in updates],
            },
        ).execute()

    data_rows = plan["data_rows"]
    fill = fill_formula_columns(service, spreadsheet_id, claim_title, sheet_gid, claim_header, start_row, end_row, data_rows)
    if fill["filled"]:
        log(f"⬇️ 下拉公式 {fill['filled']} 格（{'、'.join(fill['columns'])}，範本第 {fill['template_row']} 列）")
    duplicates = find_duplicates(service, spreadsheet_id, claim_title, claim_header, data_rows)
    dup_col = fill["dup_col"] if fill["dup_col"] is not None else _header_index(claim_header, "審核備註", CLAIM_SHEET_TITLE)
    for row, others in duplicates.items():
        plan["issues"].append({"row": row, "col": dup_col, "key": "duplicate", "type": "duplicate",
                               "detail": "與第 " + "、".join(map(str, others)) + " 列"})
    plan["duplicates"] = duplicates
    plan["filled_formulas"] = fill["filled"]
    checked_cols = sorted(set(plan["checked_cols"]) | {dup_col})

    apply_issue_marks(service, spreadsheet_id, claim_title, sheet_gid, start_row, end_row, plan["issues"], checked_cols)
    link_map_cells(service, spreadsheet_id, sheet_gid, _header_index(claim_header, "實際跨區2", CLAIM_SHEET_TITLE),
                   plan["map_links"])

    plan.update(area=area, spreadsheet_id=spreadsheet_id, sheet_title=claim_title, start_row=start_row, end_row=end_row, period=period)
    return plan


def fill_formula_columns(service, spreadsheet_id: str, sheet_title: str, sheet_gid: int,
                         claim_header: list[Any], start_row: int, end_row: int,
                         data_rows: list[int]) -> dict[str, Any]:
    """AG～AR 有公式的欄位（例如 AQ =AN&AO、AR =COUNTIFS 檢查重複）往下拉到範圍內缺公式的列。

    範本用起始列以上最近一列有公式的列（沒有就用範圍內第一列有公式的列），
    只填空白格，不覆蓋已有的值或公式。
    """
    first = _header_index(claim_header, "實際跨區2", CLAIM_SHEET_TITLE)
    last = _header_index(claim_header, "審核備註", CLAIM_SHEET_TITLE) + 1
    result = {"filled": 0, "columns": [], "template_row": None, "dup_col": None}
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        ranges=[f"'{sheet_title}'!{column_letter(first)}2:{column_letter(last)}{end_row}"],
        fields="sheets.data.rowData.values.userEnteredValue",
    ).execute()
    row_data = ((meta.get("sheets") or [{}])[0].get("data") or [{}])[0].get("rowData", [])

    def cell(row: int, col: int) -> dict[str, Any]:
        values = row_data[row - 2].get("values", []) if 0 <= row - 2 < len(row_data) else []
        i = col - first
        return (values[i].get("userEnteredValue") or {}) if 0 <= i < len(values) else {}

    def formula_cols(row: int) -> list[int]:
        return [c for c in range(first, last + 1) if "formulaValue" in cell(row, c)]

    template = next((r for r in range(start_row - 1, 1, -1) if formula_cols(r)), None)
    if template is None:
        template = next((r for r in range(start_row, end_row + 1) if formula_cols(r)), None)
    if template is None:
        return result
    result["template_row"] = template

    requests = []
    for col in formula_cols(template):
        if str(cell(template, col)["formulaValue"]).lower().startswith("=countif"):
            result["dup_col"] = col
        targets = [r for r in data_rows if r != template and not cell(r, col)]
        if not targets:
            continue
        result["columns"].append(column_letter(col))
        for r in targets:
            requests.append({"copyPaste": {
                "source": {"sheetId": sheet_gid, "startRowIndex": template - 1, "endRowIndex": template,
                           "startColumnIndex": col, "endColumnIndex": col + 1},
                "destination": {"sheetId": sheet_gid, "startRowIndex": r - 1, "endRowIndex": r,
                                "startColumnIndex": col, "endColumnIndex": col + 1},
                "pasteType": "PASTE_FORMULA",
            }})
    if requests:
        service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": requests}).execute()
    result["filled"] = len(requests)
    return result


def find_duplicates(service, spreadsheet_id: str, sheet_title: str, claim_header: list[Any],
                    data_rows: list[int]) -> dict[int, list[int]]:
    """與 AR =COUNTIFS(AQ:AQ,AQ,AK:AK,AK) 同規則：專員姓名_重複＋（請款備註＆審核補貼）相同即重複。

    回傳 {範圍內重複的列: [與它重複的其他列]}；比對整張表，不只範圍內。
    """
    ak = _header_index(claim_header, "專員姓名_重複", CLAIM_SHEET_TITLE)
    an = _header_index(claim_header, "請款備註", CLAIM_SHEET_TITLE)
    ao = _header_index(claim_header, "審核補貼", CLAIM_SHEET_TITLE)
    lo, hi = min(ak, an, ao), max(ak, an, ao)
    rows = _read(service, spreadsheet_id, f"'{sheet_title}'!{column_letter(lo)}2:{column_letter(hi)}")
    groups: dict[tuple[str, str], list[int]] = {}
    for offset, row in enumerate(rows):
        def get(i: int) -> str:
            return _clean(row[i - lo]) if i - lo < len(row) else ""
        if not get(an):
            continue
        groups.setdefault((get(ak), get(an) + get(ao)), []).append(offset + 2)
    duplicates = {}
    for members in groups.values():
        if len(members) < 2:
            continue
        for r in members:
            if r in data_rows:
                duplicates[r] = [m for m in members if m != r]
    return duplicates


def link_map_cells(service, spreadsheet_id: str, sheet_gid: int, col: int, map_links: dict[int, str]) -> None:
    """AG 地圖連結加上超連結格式，可以直接點開（儲存格文字仍是網址本身）。"""
    requests = [{"repeatCell": {
        "range": {"sheetId": sheet_gid, "startRowIndex": row - 1, "endRowIndex": row,
                  "startColumnIndex": col, "endColumnIndex": col + 1},
        "cell": {"userEnteredFormat": {"textFormat": {"link": {"uri": url}}}},
        "fields": "userEnteredFormat.textFormat.link",
    }} for row, url in sorted(map_links.items())]
    if requests:
        service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": requests}).execute()


def apply_issue_marks(service, spreadsheet_id: str, sheet_title: str, sheet_gid: int,
                      start_row: int, end_row: int, issues: list[dict[str, Any]],
                      checked_cols: list[int]) -> None:
    """問題格依類型上底色＋備註；範圍內先前標過、這次已沒問題的格子清掉底色與備註。"""
    issue_colors = {t: _hex_to_rgb(c) for t, (c, _) in ISSUE_TYPES.items()}
    marked: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for issue in issues:
        marked.setdefault((issue["row"], issue["col"]), []).append(issue)

    requests: list[dict[str, Any]] = []

    def cell_request(row: int, col: int, cell: dict[str, Any], fields: str) -> dict[str, Any]:
        return {"repeatCell": {
            "range": {"sheetId": sheet_gid, "startRowIndex": row - 1, "endRowIndex": row,
                      "startColumnIndex": col, "endColumnIndex": col + 1},
            "cell": cell, "fields": fields,
        }}

    # 清掉舊標記：只動備註以 ⚠️ 開頭（本功能標的）的格子，人工上的底色不碰
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        ranges=[f"'{sheet_title}'!A{start_row}:{column_letter(max(checked_cols))}{end_row}"],
        fields="sheets.data.rowData.values.note",
    ).execute()
    row_data = ((meta.get("sheets") or [{}])[0].get("data") or [{}])[0].get("rowData", [])
    for offset, row_info in enumerate(row_data):
        row = start_row + offset
        for col, cell in enumerate(row_info.get("values", [])):
            if col not in checked_cols or (row, col) in marked:
                continue
            if str(cell.get("note", "")).startswith(ISSUE_NOTE_PREFIX):
                requests.append(cell_request(
                    row, col,
                    {"userEnteredFormat": {"backgroundColor": {"red": 1, "green": 1, "blue": 1}}, "note": ""},
                    "userEnteredFormat.backgroundColor,note",
                ))

    for (row, col), cell_issues in sorted(marked.items()):
        lines = [f"{ISSUE_NOTE_PREFIX} {ISSUE_TYPES[i['type']][1]}" + (f"：{i['detail']}" if i["detail"] else "")
                 for i in cell_issues]
        requests.append(cell_request(
            row, col,
            {"userEnteredFormat": {"backgroundColor": issue_colors[cell_issues[0]["type"]]}, "note": "\n".join(lines)},
            "userEnteredFormat.backgroundColor,note",
        ))

    if requests:
        service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": requests}).execute()


def format_batch_result(result: dict[str, Any]) -> str:
    counts = result["counts"]
    lines = [
        f"✅ {result['area']}專員請款 第 {result['start_row']}～{result['end_row']} 列完成"
        f"（共 {result['rows']} 列，更新 {len(result['updates'])} 格）",
        f"AJ 給付期別 {result['period']}：{counts['period']} 格｜AD：{counts['addr1']}｜AE：{counts['addr2']}｜"
        f"AF：{counts['area_pair']}｜AG：{counts['map_link']}｜AN：{counts['remark']}",
    ]
    filled = {"AC": counts["staff_addr"], "AH": counts["check1"], "AI": counts["check2"],
              "AK": counts["staff_dup"], "AL": counts["item_display"], "AM": counts["subsidy"]}
    if any(filled.values()):
        lines.append("🧩 補上空白欄位（GAS 漏算）：" + "｜".join(f"{k}：{v}" for k, v in filled.items() if v))
    for key, label in (("addr1", "AD"), ("addr2", "AE")):
        rows = result.get("backend_rows", {}).get(key)
        if rows:
            lines.append(f"🍋 {label} 由檸檬後台訂單補上地址：第 {'、'.join(map(str, rows))} 列")
    if result["missing_addr1"]:
        lines.append(f"⚠️ AD 專員個人資料與檸檬後台都查無顧客地址（保留原值，原因寫在儲存格備註）："
                     f"第 {'、'.join(map(str, result['missing_addr1']))} 列")
    issue_counts: dict[str, int] = {}
    for issue in result.get("issues", []):
        issue_counts[issue["type"]] = issue_counts.get(issue["type"], 0) + 1
    if issue_counts:
        lines.append("🎨 已上底色並加備註：" + "｜".join(
            f"{ISSUE_TYPES[t][1].split('（')[0]} {n} 格" for t, n in issue_counts.items()))
    if result["missing_addr2"]:
        lines.append(f"⚠️ AE 專員個人資料與檸檬後台都查無第二位顧客地址（保留原值，原因寫在儲存格備註）："
                     f"第 {'、'.join(map(str, result['missing_addr2']))} 列")
    return "\n".join(lines)


def describe_columns(claim_header: list[Any], staff_rows: list[list[Any]], address_book: AddressBook) -> str:
    """執行前檢查：列出地址對照與專員請款用到的欄位位置（缺欄位時 _header_index 會直接報錯）。"""
    staff_positions = [
        f"{column_letter(_header_index(staff_rows[0], name, STAFF_SHEET_TITLE))} {name}"
        for name in STAFF_HEADERS.values()
    ]
    claim_positions = [
        f"{column_letter(_header_index(claim_header, name, CLAIM_SHEET_TITLE))} {name}"
        for name in CLAIM_HEADERS.values()
    ]
    return (
        f"🔍 地址對照（{STAFF_SHEET_TITLE}）：{'、'.join(staff_positions)}｜"
        f"有效 {address_book.count} 筆（共 {len(staff_rows) - 1} 列）\n"
        f"🔍 {CLAIM_SHEET_TITLE}欄位：{'、'.join(claim_positions)}"
    )
