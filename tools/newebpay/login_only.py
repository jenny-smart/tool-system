from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

from tools.invoice_center.chrome_cdp import (
    DEFAULT_CDP_URL,
    connect_existing_chrome,
    find_existing_page,
)

from tools.common.site_login.newebpay import login
from tools.newebpay.download_reports import DEFAULT_ACCOUNTS_FILE, AreaAccount, load_accounts


def wait_for_login(page: Page, account: AreaAccount, timeout: float | None = None) -> None:
    """只登入藍新（共用 tools/common/site_login/newebpay）；驗證碼時間同其他藍新功能。"""
    if timeout is None:
        login(page, account)
    else:
        login(page, account, timeout=timeout)
    print(f"[{account.area}] 藍新登入完成。")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="只登入藍新，不查詢或下載資料")
    parser.add_argument("--area", required=True, help="登入地區，例如：台北、台中")
    parser.add_argument("--accounts-file", type=Path, default=DEFAULT_ACCOUNTS_FILE)
    parser.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    account = load_accounts(args.accounts_file.expanduser(), args.area)[0]
    with sync_playwright() as playwright:
        _browser, context = connect_existing_chrome(playwright, args.cdp_url)
        page = find_existing_page(context, ("newebpay.com",)) or context.new_page()
        wait_for_login(page, account)
        print(f"藍新 {account.area} 登入完成；瀏覽器保留供後續下載。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
