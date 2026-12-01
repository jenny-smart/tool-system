from __future__ import annotations

from contextlib import ExitStack

import argparse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import Page, sync_playwright

from tools.bank_statement.accounts import DEFAULT_ACCOUNTS_FILE, load_account
from tools.bank_statement.fubon_agent import run_download, report_query_start
from tools.common.site_login.fubon import ensure_login, logout_quietly
from tools.bank_statement.fubon_supply_purchase_filter import merge_by_account, pending_supply_purchases, split_groups
from tools.bank_statement.fubon_transfer_common import (
    SavedAccountNotFound,
    choose_immediate_date,
    choose_manual_destination,
    choose_saved_destination,
    choose_source_account,
    fill_manual_destination,
    fill_row_inputs,
    open_transfer_form,
    wait_user_completed_transfer,
)
from tools.bank_statement.internal_payment_registry import (
    SUPPLY_PURCHASE_TYPE,
    read_report_values,
    resolve_report_location,
)
from tools.common.config_loader import get_sheets_service
from tools.bank_statement.open_login import current_fubon_page
from tools.invoice_center.chrome_cdp import DEFAULT_CDP_URL, connect_existing_chrome


def _month_display(month: str) -> str:
    """把 YYYYMM 轉成留言用的月份顯示（取月份兩碼，例如 "202608" -> "08"）。"""
    digits = "".join(ch for ch in month if ch.isdigit())
    return digits[-2:] if len(digits) >= 2 else digits


def _choose_supply_purchase_destination(page: Page, item: dict[str, object]) -> None:
    """常用轉入帳號先找與廠商同名的，再找與報表 O 欄相同帳號的；都找不到才依報表自行輸入。"""
    supplier = str(item.get("supplier") or "").strip()
    account_number = str(item.get("account_number") or "").strip()
    if supplier or account_number:
        try:
            choose_saved_destination(page, supplier or account_number, account_number=account_number)
            print(f"已選擇常用轉入帳號：{supplier or account_number}")
            return
        except SavedAccountNotFound:
            print(f"常用轉入帳號找不到同名廠商「{supplier}」或相同帳號「{account_number}」，"
                  "改用報表銀行代碼＋帳號自行輸入。")
    else:
        print("廠商名稱與帳號都空白，改用報表帳號自行輸入。")

    choose_manual_destination(page)
    # 點「自行輸入」後，富邦會以 AJAX 建立銀行代碼下拉元件；稍候再填值，
    # 避免剛從常用帳號彈窗退回時抓到尚未完成更新的舊元件。
    page.wait_for_timeout(800)
    fill_manual_destination(page, str(item["bank_code"]), str(item["account_number"]))
    print(f"轉入帳號已填入：{item['bank_code']}／{item['account_number']}")


def fill_supply_purchase(
    page: Page, area: str, source_account: str, month: str, item: dict[str, object]
) -> None:
    page = open_transfer_form(page)
    choose_source_account(page, area, source_account)

    _choose_supply_purchase_destination(page, item)
    page.wait_for_timeout(800)

    fill_row_inputs(page, "轉帳金額", [str(item["amount"])])
    print(f"轉帳金額已填入：{item['amount']}")
    page.wait_for_timeout(800)

    choose_immediate_date(page)
    print("交易日期已選擇：立即。")
    page.wait_for_timeout(800)

    month_display = _month_display(month)
    fill_row_inputs(page, "給自己", [f"{month_display}月清潔用品"])
    fill_row_inputs(page, "給對方", [f"{month_display}月檸檬家事"])
    print("留言欄位已填寫完成。")
    page.wait_for_timeout(800)

    print("欄位已填寫完成，請人工核對後自行按「確認」送出（不會自動送出）。")


def prepare(area: str, month: str, rows: set[int], split_rows: set[int] = frozenset(),
            merge_rows: set[int] | None = None) -> dict:
    """進銀行前先讀報表、挑出該月份勾選的待付款（失敗就不登入富邦）。

    merge_rows 沒給（單獨頁面）：rows 是依帳號合併後每筆的第一列，split_rows 是取消「合併」的筆。
    merge_rows 有給（整合執行，可為空集合）：rows 是各自的列號，預設每列各自轉帳，
    只有 merge_rows 裡同一銀行帳號的列合併成一筆。"""
    values = read_report_values(SUPPLY_PURCHASE_TYPE, area)
    if merge_rows is not None:
        singles = [item for item in pending_supply_purchases(values, month, merge=False)
                   if int(item["sheet_row"]) in rows]
        selected = sorted(
            merge_by_account([item for item in singles if int(item["sheet_row"]) in merge_rows])
            + [item for item in singles if int(item["sheet_row"]) not in merge_rows],
            key=lambda m: int(m["sheet_row"]),
        )
    else:
        candidates = pending_supply_purchases(values, month)
        selected = [item for item in candidates if int(item["sheet_row"]) in rows]
        selected = split_groups(values, month, selected, split_rows) if selected else selected
    if not selected:
        raise ValueError("勾選列中沒有符合採購月份、且 N/O 欄皆非空白的資料")
    spreadsheet_id, sheet_title = resolve_report_location(SUPPLY_PURCHASE_TYPE, area)
    return {"selected": selected, "month": month, "spreadsheet_id": spreadsheet_id,
            "sheet_title": sheet_title, "service": get_sheets_service()}


def pay(context, page: Page, area: str, account, prepared: dict) -> Page:
    """在已登入的富邦頁面逐筆付款並回填 Q 欄（不下載明細、不登出）。"""
    month = prepared["month"]
    escaped_title = prepared["sheet_title"].replace("'", "''")
    for item in prepared["selected"]:
        rows_desc = "、".join(str(r) for r in item["rows"])
        print(
            f"準備第 {rows_desc} 列（{item['supplier']}）／"
            f"{item['bank_code']}／{item['account_number']}／NT$ {item['amount']}"
        )
        fill_supply_purchase(page, area, account.bank_account, month, item)
        completed_at = wait_user_completed_transfer(
            page,
            require_completed_at=True,
            expected_amount=str(item["amount"]),
            expected_account=str(item["account_number"]),
        )
        payment_date = datetime.strptime(
            completed_at[:10], "%Y-%m-%d"
        ).strftime("%Y/%m/%d")
        try:
            prepared["service"].spreadsheets().values().batchUpdate(
                spreadsheetId=prepared["spreadsheet_id"],
                body={
                    "valueInputOption": "USER_ENTERED",
                    "data": [
                        {
                            "range": f"'{escaped_title}'!Q{row}",
                            "values": [[payment_date]],
                        }
                        for row in item["rows"]
                    ],
                },
            ).execute()
        except Exception as exc:
            raise RuntimeError(
                f"第 {rows_desc} 列付款已完成，但 Q 欄日期回填失敗；"
                "已停止，請人工確認，勿重複付款。"
            ) from exc
        print(f"已回填第 {rows_desc} 列 Q 欄：{payment_date}")
        page = current_fubon_page(context, page) or page
    print(f"全部勾選的 {month} 清潔用品採購均已完成付款並回填 Q 欄。")
    return page


def run(area: str, month: str, rows: set[int], accounts_file: Path, cdp_url: str,
        split_rows: set[int] = frozenset()) -> int:
    prepared = prepare(area, month, rows, split_rows)
    account = load_account("fubon", area, accounts_file.expanduser())
    with sync_playwright() as playwright, ExitStack() as cleanup:
        _browser, context = connect_existing_chrome(playwright, cdp_url)
        page = ensure_login(context, account)
        cleanup.callback(logout_quietly, context, page)  # 轉帳／下載做完（成功或失敗）一律登出
        page = pay(context, page, area, account, prepared)
        print("開始下載富邦明細（財報最後一列日期～今天）。")
        today = datetime.now(ZoneInfo("Asia/Taipei")).date()
        run_download(context, page, account, report_query_start(account, today), today)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="依清潔用品採購報表準備富邦臺幣轉帳")
    parser.add_argument("--area", required=True, choices=("台北", "台中"))
    parser.add_argument("--month", required=True, help="採購月份，例如 2026/08")
    parser.add_argument("--rows", required=True, help="勾選的工作表列號，以逗號分隔")
    parser.add_argument("--split-rows", default="", help="取消「合併」的列號（同帳號改成各自轉帳），以逗號分隔")
    parser.add_argument("--accounts-file", type=Path, default=DEFAULT_ACCOUNTS_FILE)
    parser.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    args = parser.parse_args()
    rows = {int(value) for value in args.rows.split(",") if value.strip().isdigit()}
    if not rows:
        raise ValueError("沒有勾選清潔用品採購資料")
    split_rows = {int(value) for value in args.split_rows.split(",") if value.strip().isdigit()}
    return run(args.area, args.month, rows, args.accounts_file, args.cdp_url, split_rows)


if __name__ == "__main__":
    raise SystemExit(main())
