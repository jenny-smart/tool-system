"""藍新帳務查詢：銷售中心「交易查詢」頁上方退款統計的「可提領餘額＋待撥款」，格子寫成公式（例 =421184+84300）
（2026-11-29 Jenny；11-15 曾改成可退款金額，原本是帳務中心「帳戶明細查詢」第一筆的本次剩餘金額），連同查詢時間
寫進主控表「現金缺口試算」的「藍新帳務日期」「藍新帳務金額」兩列（各地區一欄），之後隨現金缺口貼到 review。

月初跟藍新收退款／發票同一次登入做（tools.newebpay.month_close --part balance）；
Tools App【藍新金流】藍新帳務查詢 也可以單獨排入本機 Agent。高雄跟新竹同一個帳號，不另外算（2026-11 Jenny）。
"""
from __future__ import annotations

import re
from datetime import date
from typing import Optional

BALANCE_URL = "https://www.newebpay.com/payment/withdraw_and_appropriation/withdraw_balance"
DATE_LABEL = "藍新帳務日期"
AMOUNT_LABEL = "藍新帳務金額"
NO_BALANCE_AREAS = ("高雄",)
MONEY_HEADERS = ("前次剩餘金額", "本次金額", "手續費", "本次剩餘金額")
_DATE_RE = re.compile(r"^\s*\d{4}-\d{2}-\d{2}")


def parse_amount(text: str) -> int:
    digits = re.sub(r"[^0-9-]", "", text or "")
    if not digits or digits == "-":
        raise ValueError(f"無法解析金額：{text}")
    return int(digits)


def parse_first_balance(rows: list[list[str]]) -> Optional[tuple[str, int]]:
    """rows＝表格每一列的格子文字（含表頭）。回傳第一筆資料的 (處理日期, 本次剩餘金額)；沒有資料回傳 None。"""
    header: list[str] = []
    for raw in rows:
        cells = [re.sub(r"\s+", "", c) for c in raw]
        if cells and _DATE_RE.match(cells[0]):
            money_headers = [h for h in header if h in MONEY_HEADERS]
            if "本次剩餘金額" not in money_headers:
                raise RuntimeError("帳戶明細查詢結果找不到「本次剩餘金額」欄；藍新頁面可能已改版")
            money_cells = [c for c in cells if "NT$" in c]
            index = money_headers.index("本次剩餘金額")
            if index >= len(money_cells):
                raise RuntimeError(f"第一筆資料的金額欄位數不對：{cells}")
            return re.sub(r"\s+", " ", raw[0]).strip(), parse_amount(money_cells[index])
        header += cells
    return None


def query_range(period: str, today: Optional[date] = None) -> tuple[str, str]:
    """自＝期別那個月 1 日，至＝下個月 1 日（不超過今天）。"""
    year, month = int(period[:4]), int(period[4:])
    start = date(year, month, 1)
    end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    end = min(end, today or date.today())
    return start.isoformat(), max(end, start).isoformat()


class SessionExpired(RuntimeError):
    """藍新登入已過期（沿用的登入狀態開帳務中心被導回登入頁）：要重新登入再查。"""


REFUNDABLE_URL = "https://www.newebpay.com/sale/Sell_center/search_transaction?count=1"
REFUND_LABELS = ("可提領餘額", "退款準備金", "藍新保留", "待撥款", "可退款金額")
REFUNDABLE_LABEL = "可退款金額"

# 找「退款統計查詢」那一塊：同時有「可提領餘額」「可退款金額」、文字最短的元素
_REFUND_BLOCK_JS = """() => {
  const all = [...document.querySelectorAll('div,section,table,ul,form')]
    .filter(e => (e.innerText || '').includes('可退款金額') && (e.innerText || '').includes('可提領餘額'));
  all.sort((a, b) => a.innerText.length - b.innerText.length);
  return all.length ? all[0].innerText : '';
}"""


def parse_refund_amounts(text: str) -> dict[str, int]:
    """退款統計那一塊的文字 → {標題: 金額}。兩種排法都可以：
    一欄一欄（「可提領餘額 421,184 元」相鄰）或先一列標題、再一列金額（照標題順序對金額）。"""
    order = [label for _pos, label in sorted((text.find(label), label) for label in REFUND_LABELS if label in text)]
    amounts = re.findall(r"(-?[\d,]+)\s*元", text)
    if len(order) == len(REFUND_LABELS) and len(amounts) >= len(order):
        return {label: parse_amount(amounts[i]) for i, label in enumerate(order)}
    found = {}
    for label in order:
        match = re.search(label + r"[^\d-]*(-?[\d,]+)\s*元", text)
        if match:
            found[label] = parse_amount(match.group(1))
    return found


def parse_refundable(text: str) -> Optional[int]:
    """可退款金額（可提領餘額＋退款準備金＋藍新保留＋待撥款）。"""
    return parse_refund_amounts(text).get(REFUNDABLE_LABEL)


# 2026-11-29 Jenny：藍新帳務金額＝可提領餘額＋待撥款，格子寫成公式（例 =421184+84300），看得出兩個數字
BALANCE_PARTS = ("可提領餘額", "待撥款")


def balance_formula(text: str) -> Optional[str]:
    amounts = parse_refund_amounts(text)
    if not all(label in amounts for label in BALANCE_PARTS):
        return None
    return "=" + "+".join(str(amounts[label]) for label in BALANCE_PARTS)


def query_balance(page, period: str) -> Optional[tuple[str, str]]:
    """藍新帳務＝銷售中心「交易查詢」頁上方退款統計的「可退款金額」（2026-11-15 Jenny 改；
    原本是帳務中心「帳戶明細查詢」第一筆的本次剩餘金額）。這是即時數字，日期記查詢當下的時間，
    所以每月 1 日要跟收退款／發票一起查。回傳 (查詢時間, 「=可提領餘額+待撥款」公式)。"""
    from datetime import datetime, timedelta, timezone

    page.goto(REFUNDABLE_URL, wait_until="domcontentloaded")
    if "login_center" in page.url or "single_login" in page.url:
        raise SessionExpired(f"藍新登入已過期，被導回登入頁（{page.url[:80]}）")
    text = ""
    for attempt in range(2):
        try:
            page.get_by_text(REFUNDABLE_LABEL).first.wait_for(state="visible", timeout=10_000)
        except Exception:
            # 退款統計收起來了：按「退款統計查詢」旁的「展開統計資料」
            toggles = page.locator("a:has-text('展開統計資料'), span:has-text('展開統計資料')")
            for i in range(toggles.count()):
                try:
                    toggles.nth(i).click()
                except Exception:
                    pass
            page.wait_for_timeout(1500)
        text = page.evaluate(_REFUND_BLOCK_JS) or ""
        if REFUNDABLE_LABEL in text:
            break
    amount = balance_formula(text)
    if amount is None:
        raise RuntimeError("交易查詢頁找不到「可提領餘額」「待撥款」；藍新頁面可能已改版")
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
    return now, amount


def write_balances(balances: dict[str, tuple[str, object]], service=None, spreadsheet_id: str = "") -> int:
    """寫進「現金缺口試算」的藍新帳務日期／金額兩列（依第 1 列的地區找欄；找不到這兩列就加在最後）。"""
    from tools.finance_management.cash_gap import CASH_GAP_SHEET_NAME, _column_letter

    if service is None:
        from tools.common.config_loader import get_master_spreadsheet_id, get_sheets_service

        service, spreadsheet_id = get_sheets_service(), get_master_spreadsheet_id()
    values = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id, range=f"'{CASH_GAP_SHEET_NAME}'!A1:G40").execute().get("values", [])
    header = [str(v).strip() for v in (values[0] if values else [])]
    labels = [str(r[0]).strip() if r else "" for r in values]
    data, formulas = [], []
    rows = {}
    for label in (DATE_LABEL, AMOUNT_LABEL):
        if label in labels:
            rows[label] = labels.index(label) + 1
        else:
            rows[label] = max(len(labels), 14) + 1 + len([1 for k in rows if k not in labels])
            data.append({"range": f"'{CASH_GAP_SHEET_NAME}'!A{rows[label]}", "values": [[label]]})
            labels += [""] * (rows[label] - len(labels))
            labels[rows[label] - 1] = label
    for area, (when, amount) in balances.items():
        if area not in header:
            continue
        col = _column_letter(header.index(area) + 1)
        data.append({"range": f"'{CASH_GAP_SHEET_NAME}'!{col}{rows[DATE_LABEL]}", "values": [[when]]})
        formulas.append({"range": f"'{CASH_GAP_SHEET_NAME}'!{col}{rows[AMOUNT_LABEL]}", "values": [[amount]]})
    if data:
        service.spreadsheets().values().batchUpdate(spreadsheetId=spreadsheet_id, body={
            "valueInputOption": "RAW", "data": data}).execute()
    if formulas:  # 金額是「=可提領餘額+待撥款」公式
        service.spreadsheets().values().batchUpdate(spreadsheetId=spreadsheet_id, body={
            "valueInputOption": "USER_ENTERED", "data": formulas}).execute()
    if data or formulas:  # 2026-12-03 Jenny：現金缺口按月份留紀錄＋最後更新時間
        from tools.finance_management.cash_gap import record_month

        try:
            record_month(service, spreadsheet_id)
        except Exception as exc:
            print(f"⚠️ 現金缺口月份紀錄失敗：{exc}", flush=True)
    return len(balances)
