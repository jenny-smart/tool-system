"""清潔異動「發票資料變更」（例：異動發票--刪除發票地址，沒有三聯）：登入鯨躍 → 開立發票查詢 → 查原發票，
停在畫面讓人工按「變更發票資料」修改（鯨躍只能改買家名稱／地址／Email／電話／備註，統編鎖住）。

2026-12 Jenny：系統不會改就停在發票異動畫面。人工改好後關掉這個分頁＝完成；逾時未關視為未完成。
"""
from __future__ import annotations

import argparse
import re
import time
from contextlib import ExitStack

from playwright.sync_api import Page, sync_playwright

from tools.invoice_center.cetustek_login_only import load_accounts
from tools.invoice_center.chrome_cdp import DEFAULT_CDP_URL, connect_existing_chrome
from tools.lemon_backend.stored_value_sheet import get_worksheet

INVOICE_QUERY_URL = "https://www.ei.com.tw/InvoiceRent/invoicequery.jsp"
INVOICE_RE = re.compile(r"[A-Z]{2}\d{8}")
MANUAL_TIMEOUT = 20 * 60
# 開立發票查詢頁的發票號碼欄位（實際 id 未確認，依序嘗試；都找不到就停在查詢頁讓人工輸入）
INVOICE_INPUT_SELECTORS = ("#invoicenumber", "#invoiceNumber", "#invoiceno", "#invoice_no",
                           "input[name='invoicenumber']", "input[name='invoiceno']")


def _cell(row: list, index: int) -> str:
    return str(row[index]).strip() if index < len(row) else ""


def row_info(values: list[list], sheet_row: int) -> dict:
    row = values[sheet_row - 1] if 0 < sheet_row <= len(values) else []
    return {"sheet_row": sheet_row, "order_no": _cell(row, 6), "customer": _cell(row, 7),
            "note": _cell(row, 10) or _cell(row, 9), "invoice": _cell(row, 23).upper()}


def _fill_invoice_number(page: Page, invoice_no: str) -> bool:
    for selector in INVOICE_INPUT_SELECTORS:
        field = page.locator(selector)
        if field.count() and field.first.is_visible():
            field.first.fill(invoice_no)
            return True
    # 依欄位標籤「發票號碼」找同一列的輸入框
    row = page.locator("tr").filter(has=page.get_by_text(re.compile(r"^\s*發票號碼"))).first
    if row.count():
        field = row.locator("input[type='text'], input:not([type])").first
        if field.count() and field.is_visible():
            field.fill(invoice_no)
            return True
    return False


def _search(page: Page, invoice_no: str) -> bool:
    page.goto(INVOICE_QUERY_URL, wait_until="domcontentloaded")
    if not _fill_invoice_number(page, invoice_no):
        return False
    button = page.locator("a[onclick='queryInvoiceList();']")
    if button.count():
        button.first.click()
    else:
        page.get_by_text("搜尋", exact=False).first.click()
    try:
        page.wait_for_load_state("networkidle", timeout=15_000)
    except Exception:
        pass
    return True


def _wait_closed(page: Page, label: str) -> bool:
    deadline = time.monotonic() + MANUAL_TIMEOUT
    while time.monotonic() < deadline:
        if page.is_closed():
            return True
        try:
            page.wait_for_timeout(1_000)
        except Exception:
            return page.is_closed()
    print(f"❌ {label} 等候人工變更發票資料逾時（{MANUAL_TIMEOUT // 60} 分鐘），視為未完成", flush=True)
    return False


def run(area: str, cdp_url: str, selected_rows: set[int]) -> int:
    values = get_worksheet(area).get_all_values()
    items = [row_info(values, n) for n in sorted(selected_rows)]
    bad = [i for i in items if not INVOICE_RE.fullmatch(i["invoice"])]
    if bad:
        raise ValueError("X 欄原發票號碼空白或格式不對：第 " + "、".join(str(i["sheet_row"]) for i in bad) + " 列")
    accounts = load_accounts(None)
    failed = False
    with sync_playwright() as playwright, ExitStack() as cleanup:
        _browser, context = connect_existing_chrome(playwright, cdp_url)
        from tools.common.site_login.cetustek import logout_quietly, open_ei_page

        login_page = open_ei_page(context, area, accounts)[0]
        cleanup.callback(logout_quietly, login_page, area)  # 整合執行中會保留登入，做完統一登出
        for item in items:
            label = f"第 {item['sheet_row']} 列 {item['order_no']} {item['customer']}"
            page = context.new_page()  # 另開分頁：人工改完關掉這個分頁＝完成，不影響登入分頁
            page.bring_to_front()
            found = _search(page, item["invoice"])
            where = f"已查出原發票 {item['invoice']}" if found else f"找不到發票號碼欄位，請自行輸入 {item['invoice']} 查詢"
            print(f"⏸ {label}：{where}。\n"
                  f"　請在這張發票按「變更發票資料」處理：{item['note'] or '（K 欄空白）'}\n"
                  f"　改好後關掉這個分頁＝完成（{MANUAL_TIMEOUT // 60} 分鐘內）", flush=True)
            if _wait_closed(page, label):
                print(f"✅ {label}：已關閉分頁，視為發票資料變更完成", flush=True)
            else:
                failed = True
                break
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="清潔異動發票資料變更：查原發票後停在鯨躍畫面人工處理")
    parser.add_argument("--area", required=True)
    parser.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    parser.add_argument("--rows", required=True)
    args = parser.parse_args()
    return run(args.area, args.cdp_url, {int(v) for v in args.rows.split(",") if v.strip().isdigit()})


if __name__ == "__main__":
    raise SystemExit(main())
