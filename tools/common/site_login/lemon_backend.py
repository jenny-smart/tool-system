"""檸檬後台（backend.lemonclean.com.tw）登入的共用入口（2026-12-02 Jenny）。

- login()／logout()：requests 工作階段（排程報表、儲值金、清潔異動回寫…）；實作在 tools/common/lemon_backend_login.py
  （那支要跟 orders-system 的複本保持一致，所以這裡只轉接）。程式結束時自動登出。
- login_page()：Playwright 瀏覽器分頁登入（異動儲值金等要操作後台畫面的功能）；不沿用別區的登入狀態。
檸檬後台沒有驗證碼，不需要跳視窗。
"""
from __future__ import annotations

import time
from typing import Any

from tools.common.lemon_backend_login import DEFAULT_LOGIN_URL, login, logout, logout_url_for  # noqa: F401

BASE_URL = DEFAULT_LOGIN_URL.rsplit("/login", 1)[0]


def _first_visible(page: Any, selectors: tuple[str, ...]) -> Any | None:
    for selector in selectors:
        locator = page.locator(selector)
        for index in range(locator.count()):
            item = locator.nth(index)
            if item.is_visible():
                return item
    return None


def login_page(page: Any, email: str, password: str, *, base_url: str = BASE_URL, area: str = "",
               check_path: str = "/purchase", timeout_ms: int = 60_000) -> None:
    """瀏覽器分頁登入後台；目前已登入（可能是別區）就先登出，避免操作錯誤區域。"""
    if not email or not password:
        raise RuntimeError(f"{area}檸檬後台帳號或密碼未設定")
    page.goto(f"{base_url}/login", wait_until="domcontentloaded", timeout=timeout_ms)
    if "/login" not in page.url:
        logout_links = page.locator('a[href*="logout"]')
        logout_href = logout_links.first.get_attribute("href") if logout_links.count() else ""
        page.goto(logout_href or f"{base_url}/logout", wait_until="domcontentloaded")
        page.goto(f"{base_url}/login", wait_until="domcontentloaded")
    if "/login" not in page.url:
        raise RuntimeError("無法登出目前後台帳號，已停止以避免操作錯誤區域")
    email_field = _first_visible(page, ('input[name="email"]', 'input[type="email"]'))
    password_field = _first_visible(page, ('input[name="password"]', 'input[type="password"]'))
    if email_field is None or password_field is None:
        raise RuntimeError("後台登入頁缺少帳號或密碼欄位")
    email_field.fill(email)
    password_field.fill(password)
    submit = _first_visible(page, ('button[type="submit"]', 'input[type="submit"]'))
    if submit is None:
        raise RuntimeError("後台登入頁找不到登入按鈕")
    submit.click()
    page.wait_for_load_state("domcontentloaded")
    page.goto(f"{base_url}{check_path}", wait_until="domcontentloaded", timeout=timeout_ms)
    if "/login" in page.url:
        raise RuntimeError(f"{area}後台登入失敗")


def logout_page(page: Any, *, base_url: str = BASE_URL) -> None:
    """瀏覽器分頁登出後台；失敗只提醒。"""
    try:
        page.goto(f"{base_url}/logout", wait_until="domcontentloaded", timeout=30_000)
        time.sleep(0.3)
    except Exception as exc:
        print(f"⚠️ 檸檬後台登出失敗：{exc}")
