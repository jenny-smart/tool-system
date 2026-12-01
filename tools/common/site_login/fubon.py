"""富邦企業網銀登入的共用入口（2026-12-02 Jenny）。

各富邦功能（明細下載、請款／內部請款／用品採購／押金退款／ATM 退款／固定費用匯款、元大薪轉的富邦端）
都呼叫 ensure_login()：接續目前畫面，已登入這區帳號就沿用，別區帳號先登出；
要登入時預填身分證字號／使用者代碼／密碼，游標放在驗證碼欄位，Chrome 視窗拉到最前面並跳 Mac 通知。
手機輸入驗證碼（fubon_mobile）不在 Mac 跳通知，改由 Tools App 跳驗證碼視窗。
"""
from __future__ import annotations

from typing import Any

from tools.common.site_login.captcha import prompt_captcha, prompt_native

SITE = "富邦"


def prefill(page: Any, account: Any, *, notify: bool = True) -> Any:
    """預填帳密並把游標放在驗證碼欄位；notify=True 時視窗拉到最前面並跳 Mac 通知。回傳實際登入的分頁。"""
    from tools.bank_statement.open_login import fill_fubon

    page = fill_fubon(page, account)  # 富邦安全鍵盤：fill_fubon 自己把游標放到驗證碼欄位
    if notify:
        prompt_captcha(page, SITE, getattr(account, "area", ""), focus=False,
                       message="帳密已預填，請輸入驗證碼並按「登入」")
    return page


def ensure_login(context: Any, account: Any) -> Any:
    """Agent Chrome 登入這區富邦（確認是這區帳號）；回傳已登入的分頁。"""
    from tools.bank_statement.fubon_agent import ensure_login as _ensure_login

    return _ensure_login(context, account)


def logout_quietly(context: Any, page: Any) -> None:
    from tools.bank_statement.fubon_agent import logout_quietly as _logout_quietly

    _logout_quietly(context, page)


def native_login(account: Any, timeout: float = 30.0) -> dict[str, object]:
    """一般 Chrome（AppleScript 控制）登入富邦。"""
    from tools.bank_statement.native_chrome import wait_for_manual_login

    return wait_for_manual_login(account, timeout)


def notify_native(account: Any) -> None:
    prompt_native(SITE, getattr(account, "area", ""), "帳密已預填，請輸入驗證碼並按「登入」")
