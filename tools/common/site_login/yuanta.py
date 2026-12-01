"""元大企業網銀登入的共用入口（2026-12-02 Jenny）。

各元大功能（明細下載、薪轉上傳、薪轉狀態查詢、元大登入）都呼叫 ensure_login()：
已登入這區統編就沿用，別區先登出；要登入時預填統編／使用者代碼／密碼，
游標放在圖形驗證碼欄位，Chrome 視窗拉到最前面並跳 Mac 通知。
"""
from __future__ import annotations

from typing import Any

from tools.common.site_login.captcha import prompt_captcha, prompt_native

SITE = "元大"
CAPTCHA_SELECTOR = "#login\\:pictCode"


def prefill(page: Any, account: Any, *, notify: bool = True) -> None:
    """Playwright 分頁預填帳密（游標放在 #login:pictCode）。"""
    from tools.bank_statement.open_login import fill_yuanta

    fill_yuanta(page, account)
    if notify:
        prompt_captcha(page, SITE, getattr(account, "area", ""), selectors=(CAPTCHA_SELECTOR,),
                       message="帳密已預填，請輸入圖形驗證碼並按「登入」")


def ensure_login(account: Any, timeout: float = 30.0) -> dict[str, object]:
    """登入這區元大（確認統編）；Agent Chrome 要先 native_yuanta.bind_yuanta_page()。"""
    from tools.bank_statement.native_yuanta import wait_for_yuanta_login

    return wait_for_yuanta_login(account, timeout)


def logout() -> None:
    from tools.bank_statement.native_yuanta import logout_yuanta

    logout_yuanta()


def notify_prefilled(account: Any, page: Any = None) -> None:
    """native_yuanta 預填完呼叫：綁定 Agent Chrome 時把視窗拉到前面；AppleScript 模式已由 Chrome activate。"""
    message = "帳密已預填，請輸入圖形驗證碼並按「登入」"
    if page is not None:
        prompt_captcha(page, SITE, getattr(account, "area", ""), selectors=(CAPTCHA_SELECTOR,), message=message)
    else:
        prompt_native(SITE, getattr(account, "area", ""), message)
