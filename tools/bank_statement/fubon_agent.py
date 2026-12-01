from __future__ import annotations

import argparse
import csv
import re
import time
from pathlib import Path

from playwright.sync_api import BrowserContext, Page, sync_playwright

from tools.bank_statement.accounts import DEFAULT_ACCOUNTS_FILE, BankAccount, load_account
from tools.bank_statement.capture import CapturedTable, copy_to_clipboard, find_fubon_statement
from tools.bank_statement.open_login import (
    LOGIN_URLS,
    current_fubon_page,
    find_account_row,
    has_visible_text,
    is_fubon_logged_in,
    open_fubon_statement,
    open_my_deposits,
    parse_date,
    wait_fubon_login,
)
from tools.bank_statement.sheet_filter import (
    query_start_from_report,
    read_and_filter,
    sync_financial_report,
    sync_fubon_master_sheet,
)
from tools.invoice_center.chrome_cdp import DEFAULT_CDP_URL, connect_existing_chrome


def existing_page(context: BrowserContext) -> Page | None:
    pages = [page for page in context.pages if "ebank.taipeifubon.com.tw" in page.url]
    logged_in = next((page for page in reversed(pages) if is_fubon_logged_in(page)), None)
    return logged_in or (pages[-1] if pages else None)


def page_shows_account(page: Page, account: BankAccount) -> bool:
    """頁面（含 frame）上是否出現這區的完整銀行帳號（台北、台中各自不同帳號）。"""
    digits = re.sub(r"\D", "", account.bank_account or "")
    if not digits:
        raise RuntimeError(f"bank_accounts.json 的富邦／{account.area} 尚未設定 bank_account，無法確認登入的是哪一區")
    for frame in [page, *page.frames]:
        try:
            text = frame.locator("body").inner_text(timeout=3000)
        except Exception:
            continue
        if digits in re.sub(r"[\s-]", "", text):
            return True
    return False


def visible_account_numbers(page: Page) -> list[str]:
    """頁面（含 frame）上看到的 12～16 碼帳號，供錯誤訊息判斷用。"""
    found: list[str] = []
    for frame in [page, *page.frames]:
        try:
            text = frame.locator("body").inner_text(timeout=3000)
        except Exception:
            continue
        for number in re.findall(r"\d{12,16}", text):
            if number not in found:
                found.append(number)
    return found


def mid_transfer_of_account(page: Page, account: BankAccount) -> bool:
    """是否停在轉帳確認頁或完成頁，且頁面上的帳號末 5 碼是這區（避免核對帳號時離開頁面、中斷轉帳）。"""
    from tools.bank_statement.fubon_transfer_common import transfer_page_stage

    suffix = re.sub(r"\D", "", account.bank_account or "")[-5:]
    if not suffix:
        return False
    try:
        if transfer_page_stage(page) not in {"confirmation", "completed"}:
            return False
    except Exception:
        return False
    for frame in [page, *page.frames]:
        try:
            text = frame.locator("body").inner_text(timeout=2000)
        except Exception:
            continue
        if suffix in re.sub(r"\D", "", text):
            return True
    return False


def verify_logged_in_account(context: BrowserContext, page: Page, account: BankAccount) -> tuple[bool, Page]:
    """到「我的存款」確認列表裡有這區的帳號；回傳（是否為這區、目前頁面）。

    用明細下載同一個 find_account_row（帳號末 5 碼＋同列有「快速功能」，最多等 10 秒），
    表格晚一點才載入也找得到；再以完整帳號比對當備援。
    """
    if not re.sub(r"\D", "", account.bank_account or ""):
        raise RuntimeError(f"bank_accounts.json 的富邦／{account.area} 尚未設定 bank_account，無法確認登入的是哪一區")
    page = open_my_deposits(context, page)
    if find_account_row(page, account, timeout_ms=10_000) is not None:
        return True, page
    return page_shows_account(page, account), page


def ensure_login(context: BrowserContext, account: BankAccount) -> Page:
    """接續目前畫面：已登入且是這區帳號就沿用；是別區帳號就先登出再登入這區。"""
    page = existing_page(context) or context.new_page()
    if is_fubon_logged_in(page):
        if mid_transfer_of_account(page, account):
            # 停在轉帳確認頁／完成頁且轉出帳號是這區：不離開頁面，讓轉帳流程從現有畫面接續
            print(f"富邦停在{account.area}帳號（{account.bank_account[-5:]}）的轉帳確認／完成頁，從現有畫面接續。")
            return page
        matched, page = verify_logged_in_account(context, page, account)
        if matched:
            print(f"偵測到富邦已登入，確認是{account.area}帳號（{account.bank_account[-5:]}），沿用目前工作階段。")
            return page
        print(f"目前登入的富邦不是{account.area}帳號（我的存款找不到 {account.bank_account[-5:]}），先登出再登入{account.area}。")
        logout_and_close(context, page)
        page = context.new_page()
    last_error: Exception | None = None
    for attempt in range(2):
        page.goto(LOGIN_URLS["fubon"], wait_until="domcontentloaded", timeout=30_000)
        try:
            from tools.common.site_login import fubon as fubon_login

            page = fubon_login.prefill(page, account)  # 游標在驗證碼欄位＋視窗拉到前面＋Mac 通知
            last_error = None
            break
        except Exception as exc:
            last_error = exc
            print(f"富邦登入預填重試 {attempt + 1}/2：{exc}")
            page = existing_page(context) or context.new_page()
            if not page.is_closed():
                page.goto(LOGIN_URLS["fubon"], wait_until="domcontentloaded", timeout=30_000)
                page.wait_for_timeout(500)
    if last_error is not None:
        raise last_error
    page = wait_fubon_login(context, page)
    matched, page = verify_logged_in_account(context, page, account)
    if not matched:
        seen = "、".join(visible_account_numbers(page)) or "沒有讀到任何帳號"
        raise RuntimeError(
            f"登入後「我的存款」找不到{account.area}帳號（末碼 {account.bank_account[-5:]}），已停止；"
            f"頁面上看到的帳號：{seen}；目前頁面：{page.url}"
        )
    print(f"已確認登入的是{account.area}帳號（{account.bank_account[-5:]}）。")
    return page


def logout_quietly(context: BrowserContext, page: Page) -> None:
    """做完一律登出富邦；登出失敗只提醒，不蓋掉原本的結果或錯誤。"""
    try:
        logout_and_close(context, page)
    except Exception as exc:
        print(f"⚠️ 富邦自動登出失敗，下次執行前請手動登出：{exc}")


def wait_statement(
    page: Page,
    timeout_seconds: int = 60,
    previous_fingerprint: tuple | None = None,
) -> CapturedTable:
    """等待查詢結果取代舊表格，並穩定後才擷取。"""
    # 富邦送出查詢後會短暫重新掛回舊結果；先等新查詢開始更新 DOM。
    page.wait_for_timeout(2_000)
    deadline = time.monotonic() + timeout_seconds
    unchanged_deadline = time.monotonic() + 10
    candidate: CapturedTable | None = None
    stable_since = 0.0
    while time.monotonic() < deadline:
        table = find_fubon_statement(page)
        if table is not None:
            now = time.monotonic()
            if previous_fingerprint is not None and table.fingerprint == previous_fingerprint:
                if now >= unchanged_deadline:
                    return table
                page.wait_for_timeout(250)
                continue
            if candidate is None or candidate.fingerprint != table.fingerprint:
                candidate = table
                stable_since = now
            elif now - stable_since >= 0.75:
                return table
        page.wait_for_timeout(250)
    raise RuntimeError("等待富邦交易明細表逾時")


def save_csv(table: CapturedTable, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(table.headers)
        writer.writerows(table.rows)


def logout_and_close(context: BrowserContext, page: Page) -> None:
    page = current_fubon_page(context, page) or page
    clicked = False
    try:
        bank_pages = [
            item for item in context.pages
            if not item.is_closed() and "ebank.taipeifubon.com.tw" in item.url
        ]
        selectors = (
            '[id="header_form:header_logout"]',
            'a[onclick*="logout" i]',
            'input[value="登出"]',
            'button:has-text("登出")',
            'a:has-text("登出")',
        )
        for bank_page in reversed(bank_pages):
            for frame in [bank_page, *bank_page.frames]:
                for selector in selectors:
                    try:
                        controls = frame.locator(selector)
                        for index in range(controls.count()):
                            control = controls.nth(index)
                            if not control.is_visible():
                                continue
                            try:
                                control.click(timeout=5_000)
                            except Exception:
                                control.evaluate("element => element.click()")
                            clicked = True
                            break
                    except Exception:
                        continue
                    if clicked:
                        break
                if clicked:
                    break
            if clicked:
                break
        if not clicked:
            raise RuntimeError("富邦找不到右上角登出按鈕")

        confirmation_clicked = False
        confirmation_deadline = time.monotonic() + 6
        while time.monotonic() < confirmation_deadline and not confirmation_clicked:
            for bank_page in list(context.pages):
                if bank_page.is_closed() or "ebank.taipeifubon.com.tw" not in bank_page.url:
                    continue
                for frame in [bank_page, *bank_page.frames]:
                    try:
                        controls = frame.get_by_text("直接登出", exact=True)
                        for index in range(controls.count()):
                            control = controls.nth(index)
                            if not control.is_visible():
                                continue
                            try:
                                control.click(timeout=5_000)
                            except Exception:
                                control.evaluate("element => element.click()")
                            confirmation_clicked = True
                            break
                    except Exception:
                        continue
                    if confirmation_clicked:
                        break
                if confirmation_clicked:
                    break
            if not confirmation_clicked:
                time.sleep(0.2)
        if not confirmation_clicked:
            raise RuntimeError("已按右上角登出，但找不到彈窗的「直接登出」")

        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            active_pages = [
                item for item in context.pages
                if not item.is_closed() and "ebank.taipeifubon.com.tw" in item.url
            ]
            if not any(is_fubon_logged_in(item) for item in active_pages):
                print("富邦已確認登出。")
                return
            page.wait_for_timeout(300)
        raise RuntimeError("已點擊富邦登出，但未確認登出成功")
    finally:
        for bank_page in list(context.pages):
            if not bank_page.is_closed() and "ebank.taipeifubon.com.tw" in bank_page.url:
                bank_page.close()
        print("富邦視窗已關閉。")


def report_query_start(account: BankAccount, end):
    """轉帳後查明細的開始日：財報「富邦更新」最後一列的日期（跟排程共用）。
    轉帳已經做完，讀財報失敗也不能中斷，退回只查當天。"""
    try:
        return query_start_from_report(account.area, "fubon", end)
    except Exception as exc:
        print(f"⚠️ 讀取財報最後一列日期失敗，改查當天明細：{exc}")
        return end


def run_download(
    context: BrowserContext,
    page: Page,
    account: BankAccount,
    start,
    end,
    output: Path | None = None,
) -> Page:
    previous_table = find_fubon_statement(page)
    page = open_fubon_statement(context, page, account, start, end)
    page = current_fubon_page(context, page) or page
    table = wait_statement(
        page,
        previous_fingerprint=(previous_table.fingerprint if previous_table else None),
    )
    if output:
        target = output.expanduser()
        save_csv(table, target)
        print(f"RESULT_FILE:{target.resolve()}")
    new_table = read_and_filter(table, account.area, "fubon")
    sheet_rows = sync_fubon_master_sheet(new_table, account.area)
    report_rows = sync_financial_report(new_table, account.area, "fubon")
    if new_table.rows:
        copy_to_clipboard(new_table)
    print(
        f"富邦明細完成：共 {len(table.rows)} 筆；新增 {len(new_table.rows)} 筆；"
        f"工作表新增 {sheet_rows} 筆；財報新增 {report_rows} 筆。"
    )
    record_result_calendar(account.area, new_table, sheet_rows, report_rows)
    return page


def _amount(value) -> float:
    text = str(value or "").replace(",", "").replace("$", "").strip()
    try:
        return float(text) if text else 0.0
    except ValueError:
        return 0.0


def statement_totals(table: CapturedTable) -> dict:
    """新增明細的筆數與金額：支出／存入（富邦 B:H＝交易日、帳務日、說明、支出、存入、餘額、備註）。"""
    def col(key: str, default: int) -> int:
        return next((i for i, h in enumerate(table.headers) if key in str(h)), default)

    out_i, in_i = col("支出", 3), col("存入", 4)
    out_rows = [r for r in table.rows if out_i < len(r) and _amount(r[out_i])]
    in_rows = [r for r in table.rows if in_i < len(r) and _amount(r[in_i])]
    return {"count": len(table.rows),
            "in_count": len(in_rows), "in_total": sum(_amount(r[in_i]) for r in in_rows),
            "out_count": len(out_rows), "out_total": sum(_amount(r[out_i]) for r in out_rows)}


def record_result_calendar(area: str, new_table: CapturedTable, sheet_rows: int, report_rows: int) -> None:
    """2026-11-24 Jenny：下載完把結果（筆數、金額）記行事曆；沒有新明細就不記。失敗只印警告。"""
    if not new_table.rows:
        return
    try:
        from tools.orders_system import calendar_notify

        t = statement_totals(new_table)
        summary = f"【富邦明細】{area} 新增 {t['count']} 筆（存入 ${t['in_total']:,.0f}／支出 ${t['out_total']:,.0f}）"
        description = "\n".join([
            f"存入 {t['in_count']} 筆，共 ${t['in_total']:,.0f}",
            f"支出 {t['out_count']} 筆，共 ${t['out_total']:,.0f}",
            f"工作表新增 {sheet_rows} 筆；財報新增 {report_rows} 筆",
        ])
        calendar_notify.create_notify_event(summary=summary, description=description, reminder_minutes=[])
        print(f"已記行事曆：{summary}")
    except Exception as exc:
        print(f"⚠️ 富邦明細結果記行事曆失敗：{exc}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="共用 Agent Chrome 執行富邦登入與明細下載")
    parser.add_argument("mode", choices=("login", "download"))
    parser.add_argument("--area", required=True, choices=("台北", "台中", "桃園", "新竹", "高雄"))
    parser.add_argument("--start", type=parse_date)
    parser.add_argument("--end", type=parse_date)
    parser.add_argument("--start-from-sheet", action="store_true",
                        help="開始日改用財報「富邦更新」最後一列的日期")
    parser.add_argument("--accounts-file", type=Path, default=DEFAULT_ACCOUNTS_FILE)
    parser.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    account = load_account("fubon", args.area, args.accounts_file.expanduser())
    if args.mode == "download" and args.start_from_sheet and args.end:
        args.start = query_start_from_report(args.area, "fubon", args.end)
    if args.mode == "download" and (not args.start or not args.end):
        raise ValueError("富邦明細下載缺少開始日期或結束日期")
    with sync_playwright() as playwright:
        _browser, context = connect_existing_chrome(playwright, args.cdp_url)
        print(f"瀏覽器：沿用 Agent Chrome（{args.cdp_url}）")
        page = ensure_login(context, account)
        if args.mode == "login":
            print(f"富邦／{args.area} 登入完成；Agent Chrome 將保持開啟。")
            return 0
        try:
            page = run_download(context, page, account, args.start, args.end, args.output)
        finally:
            logout_and_close(context, page)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
