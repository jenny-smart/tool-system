from __future__ import annotations

from contextlib import ExitStack

import argparse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import Page, sync_playwright

from tools.bank_statement.accounts import DEFAULT_ACCOUNTS_FILE, load_account
from tools.finance_management.refund_guard import ready_for_refund, ready_items, refunded_status
from tools.bank_statement.fubon_agent import run_download, report_query_start
from tools.common.site_login.fubon import ensure_login, logout_quietly
from tools.bank_statement.fubon_refund_filter import merge_by_account, pending_atm_refunds
from tools.bank_statement.fubon_transfer_common import (
    choose_immediate_date,
    choose_manual_destination,
    choose_source_account,
    click_text,
    fill_manual_destination,
    fill_row_inputs,
    open_transfer_form,
    wait_confirmation,
    wait_user_completed_transfer,
)
from tools.bank_statement.open_login import current_fubon_page
from tools.invoice_center.chrome_cdp import DEFAULT_CDP_URL, connect_existing_chrome
from tools.memo_system.change_order import get_worksheet


def fill_refund(
    page: Page, area: str, source_account: str, item: dict[str, object]
) -> None:
    page = open_transfer_form(page)
    choose_source_account(page, area, source_account)

    choose_manual_destination(page)
    print("轉入帳號已切換為自行輸入。")
    page.wait_for_timeout(800)

    fill_manual_destination(
        page, str(item["bank_code"]), str(item["account_number"])
    )
    print(f"轉入帳號已填入：P={item['bank_code']}／Q={item['account_number']}")
    page.wait_for_timeout(800)

    fill_row_inputs(page, "轉帳金額", [str(item["amount"])])
    print(f"轉帳金額已填入：{item['amount']}")
    page.wait_for_timeout(800)

    choose_immediate_date(page)
    print("交易日期已選擇：立即。")
    page.wait_for_timeout(800)

    fill_row_inputs(page, "給自己", [f"清潔{item['customer']}退"])
    fill_row_inputs(page, "給對方", ["檸檬家事"])
    print("留言欄位已填寫完成。")
    page.wait_for_timeout(800)

    click_text(page, "確認", exact=True)
    print("已點擊確認，等待進入確認資料頁。")
    wait_confirmation(page)


def run(area: str, rows: set[int], accounts_file: Path, cdp_url: str, merge_rows: set[int] = frozenset()) -> int:
    worksheet = get_worksheet(area)
    values = worksheet.get_all_values()
    candidates = pending_atm_refunds(values)
    selected = [item for item in candidates if int(item["sheet_row"]) in rows]
    if not selected:
        raise ValueError("勾選列中沒有符合 B=待退款／VIP待退券、R=ATM 且 P/Q/T 完整的資料")

    zero_amount = [item for item in selected if item["amount"] == "0"]
    if zero_amount:
        rows_desc = "、".join(
            f"第{item['sheet_row']}列（{item['customer']}）" for item in zero_amount
        )
        print(f"⚠️ 轉帳金額（T欄）為 0，已略過：{rows_desc}")
    selected = [item for item in selected if item["amount"] != "0"]
    if not selected:
        raise ValueError("勾選列的轉帳金額（T欄）皆為 0，請先確認金額後再執行")
    selected = ready_items(values, selected)  # 登入富邦前先排除缺折讓單號的列
    if not selected:
        print("沒有可退款的列（缺折讓單或 VIP 尚未歸零），不登入富邦。")
        return 0
    # 勾了「合併」且轉入帳號相同的列合併成一筆轉帳（金額加總），轉完每一列都回寫
    selected = sorted(
        merge_by_account([item for item in selected if int(item["sheet_row"]) in merge_rows])
        + [item for item in selected if int(item["sheet_row"]) not in merge_rows],
        key=lambda m: int(m["sheet_row"]),
    )
    for item in selected:
        if item.get("members"):
            print(f"合併：第 {'、'.join(map(str, item['rows']))} 列（{item['customer']}），合計 NT$ {item['amount']}")

    account = load_account("fubon", area, accounts_file.expanduser())
    with sync_playwright() as playwright, ExitStack() as cleanup:
        _browser, context = connect_existing_chrome(playwright, cdp_url)
        page = ensure_login(context, account)
        cleanup.callback(logout_quietly, context, page)  # 轉帳／下載做完（成功或失敗）一律登出
        try:
            for item in selected:
                members = item.get("members") or [item]
                if not all([ready_for_refund(worksheet, int(m["sheet_row"])) for m in members]):
                    continue  # 有原發票但折讓單未開成功／未回填：不退款（合併的任一列不行就整筆不退）
                print(
                    f"準備第 {'、'.join(str(m['sheet_row']) for m in members)} 列：{item['customer']}／"
                    f"P={item['bank_code']}／Q={item['account_number']}／NT$ {item['amount']}"
                )
                fill_refund(page, area, account.bank_account, item)
                print("已進入富邦確認資料頁。")
                # 等人工輸入密碼，並確認完成頁同時有本筆帳號、金額及交易時間。
                completed_at = wait_user_completed_transfer(
                    page,
                    require_completed_at=True,
                    expected_amount=str(item["amount"]),
                    expected_account=str(item["account_number"]),
                )
                for member in members:
                    done_status = refunded_status(str(member.get("status", "")))
                    worksheet.batch_update(
                        [
                            {"range": f"AC{member['sheet_row']}", "values": [[completed_at]]},
                            {"range": f"B{member['sheet_row']}", "values": [[done_status]]},
                        ],
                        value_input_option="USER_ENTERED",
                    )
                    print(
                        f"已回寫第 {member['sheet_row']} 列："
                        f"AC={completed_at}／B={done_status}"
                    )
                page = current_fubon_page(context, page) or page
            print("全部勾選資料均已完成退款；開始下載富邦明細（財報最後一列日期～今天）。")
            today = datetime.now(ZoneInfo("Asia/Taipei")).date()
            page = run_download(context, page, account, report_query_start(account, today), today)
            print("富邦 ATM 退款及明細下載全部完成。")
        except Exception:
            # 錯誤照常往外拋；登出由上面的 cleanup 負責。
            raise
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="依清潔異動工作表準備富邦 ATM 退款")
    parser.add_argument("--area", required=True, choices=("台北", "台中"))
    parser.add_argument("--rows", required=True, help="勾選的工作表列號，以逗號分隔")
    parser.add_argument("--merge-rows", default="", help="勾了「合併」的列號（同一轉入帳號合併成一筆轉帳），以逗號分隔")
    parser.add_argument("--accounts-file", type=Path, default=DEFAULT_ACCOUNTS_FILE)
    parser.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    args = parser.parse_args()
    rows = {int(value) for value in args.rows.split(",") if value.strip().isdigit()}
    if not rows:
        raise ValueError("沒有勾選 ATM 退款資料")
    merge_rows = {int(value) for value in args.merge_rows.split(",") if value.strip().isdigit()}
    return run(args.area, rows, args.accounts_file, args.cdp_url, merge_rows)


if __name__ == "__main__":
    raise SystemExit(main())
