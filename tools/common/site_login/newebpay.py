"""藍新金流企業會員登入的唯一共用流程（2026-12-02 Jenny：原本 download_reports／invoice_amounts／login_only 各一份）。

所有藍新功能（收退款下載、手續費發票金額、帳務查詢、月結、待退款、快速付款核對、藍新登入）都呼叫 login()：
  - 已登入這區帳號 → 直接沿用；登入的是別區 → 先登出
  - 預填統編／帳號／密碼，游標直接放在驗證碼欄位，Chrome 視窗拉到最前面並跳 Mac 通知
  - 驗證碼錯誤被退回、或 MEM50012 登入失效 → 自動重新預填並再提醒一次
  - 進入會員後台後核對頁首帳號是這區才算成功
account 只需要 area／company_id／account／password 四個屬性。
"""
from __future__ import annotations

import re
import sys
import time
from typing import Any, Iterable

from tools.common.site_login.captcha import prompt_captcha

SITE = "藍新"
BASE_URL = "https://www.newebpay.com"
LOGIN_URL = f"{BASE_URL}/main/login_center/single_login"
LOGOUT_URL = f"{BASE_URL}/company/company_procedures/logout"
LOGIN_PATH = "/main/login_center/single_login"
MEMBER_PATHS = ("/sale/", "/invoice/", "/payment/")

# 等人工輸入驗證碼的時間（秒）；原本 30 秒太短，人在電腦前也常來不及
LOGIN_WAIT_SECONDS = 180

COMPANY_SELECTORS = ("#com_login .MoComUbn", ".MoComUbn", 'input[name="LoginUBN"]')
ACCOUNT_SELECTORS = ("#com_login .MoComId", ".MoComId", 'input[name="LoginID"]')
PASSWORD_SELECTORS = ("#com_login .MoComPwd", ".MoComPwd", 'input[name="LoginPWD"]')
CAPTCHA_SELECTORS = ("#com_login .MoComCaptcha", "#com_login input[placeholder*='驗證碼']",
                     ".MoComCaptcha", 'input[name="LoginCAPTCHA"]')
ENTERPRISE_TAB_SELECTORS = ('a[href="#com_login"]', '[data-target="#com_login"]',
                            'a:has-text("企業會員登入")', 'a:has-text("企業會員")', 'button:has-text("企業會員")')

_PAGE_LISTENERS: dict[int, dict[str, object]] = {}


def visible_login_field(page: Any, selectors: Iterable[str]) -> Any | None:
    for selector in selectors:
        locator = page.locator(selector)
        for index in range(locator.count()):
            item = locator.nth(index)
            if item.is_visible():
                return item
    return None


def on_login_page(page: Any) -> bool:
    return LOGIN_PATH in (page.url or "")


def prepare_enterprise_login(page: Any, timeout: float = 20) -> tuple[Any, Any, Any]:
    """開登入頁、切到企業會員分頁，回傳可見的（統編、帳號、密碼）欄位。
    藍新同時保留桌機／行動版登入分頁，第一個相符元素可能是隱藏的，一律找可見的。"""
    if not on_login_page(page):
        page.goto(LOGIN_URL, wait_until="domcontentloaded")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        tab = visible_login_field(page, ENTERPRISE_TAB_SELECTORS)
        if tab is not None:
            try:
                tab.click(timeout=2_000)
            except Exception:
                pass
        company_id = visible_login_field(page, COMPANY_SELECTORS)
        account = visible_login_field(page, ACCOUNT_SELECTORS)
        password = visible_login_field(page, PASSWORD_SELECTORS)
        if company_id is not None and account is not None and password is not None:
            return company_id, account, password
        page.wait_for_timeout(300)
    raise RuntimeError(f"找不到可見的企業會員登入欄位，頁面：{page.url}")


def fill_enterprise_login(page: Any, account: Any, *, prompt: bool = True, message: str = "") -> None:
    """預填企業帳密；prompt=True 時游標放到驗證碼欄位、視窗拉到前面並跳通知。"""
    company_id, account_field, password = prepare_enterprise_login(page)
    company_id.fill(account.company_id)
    account_field.fill(account.account)
    password.fill(account.password)
    if prompt:
        from tools.invoice_center.chrome_cdp import focus_login_page

        focus_login_page(page, ("newebpay.com",))  # 只留這一個藍新視窗
        prompt_captcha(page, SITE, account.area, anchor=password, selectors=CAPTCHA_SELECTORS,
                       message=message or "企業帳密已預填，請輸入驗證碼並按「企業會員登入」")


def logged_in_member(page: Any, timeout_ms: int = 5_000) -> str:
    """頁首「lemon25您好，您管理的公司為…」的會員帳號；讀不到回傳空字串。"""
    deadline = time.monotonic() + timeout_ms / 1000
    while True:
        try:
            match = re.search(r"([A-Za-z0-9_.@-]+)\s*您好", page.locator("body").inner_text(timeout=2_000))
            if match:
                return match.group(1)
        except Exception:
            pass
        if time.monotonic() >= deadline:
            return ""
        page.wait_for_timeout(300)


def is_expected_member(page: Any, account: Any) -> bool:
    """登入中的會員帳號是否為這區（帳密檔 account）。"""
    expected = str(account.account or "").strip().lower()
    if not expected:
        raise RuntimeError(f"藍新帳密檔的{account.area}尚未設定 account，無法確認登入的是哪一區")
    return logged_in_member(page).strip().lower() == expected


def check_member_after_login(page: Any, account: Any) -> None:
    """登入後再確認一次是這區帳號，不是就停止（不在別區帳號下查詢或退款）。"""
    if not is_expected_member(page, account):
        raise RuntimeError(
            f"藍新登入的會員帳號（{logged_in_member(page, 1_000) or '讀不到'}）不是{account.area}（{account.account}），已停止"
        )
    print(f"[{account.area}] 已確認登入的是{account.area}藍新帳號（{account.account}）。")


def replace_listener(page: Any, event: str, handler) -> None:
    """同一個分頁同一種事件只留一個處理函式。
    逐區登入共用同一個分頁時，舊地區的 dialog 處理函式若留著，會搶先按掉對話框，
    新地區收不到「查無交易資料」之類的訊息而誤判逾時（2026-11-01 月初整合執行實際發生）。"""
    listeners = _PAGE_LISTENERS.setdefault(id(page), {})
    old = listeners.get(event)
    if old is not None:
        try:
            page.remove_listener(event, old)
        except Exception:
            pass
    page.on(event, handler)
    listeners[event] = handler


def accept_dialog(dialog: object) -> None:
    try:
        getattr(dialog, "accept")()
    except Exception:
        pass  # 已經被按掉了


def logout(page: Any, area: str) -> None:
    page.goto(LOGOUT_URL, wait_until="domcontentloaded")
    try:
        page.wait_for_url(f"**{LOGIN_PATH}**", timeout=30_000)
    except Exception:
        page.goto(LOGIN_URL, wait_until="domcontentloaded")
    print(f"[{area}] 藍新已登出。")


def logout_quietly(page: Any, area: str) -> None:
    try:
        if page is not None and not page.is_closed():
            logout(page, area)
    except Exception as exc:
        print(f"[{area}] ⚠️ 藍新自動登出失敗，下次執行前請手動登出：{exc}")


def login(page: Any, account: Any, timeout: float = LOGIN_WAIT_SECONDS) -> list[str]:
    """登入這區藍新企業會員並回傳藍新對話框訊息清單。
    清單會持續收集登入後的訊息（例如「查無交易資料」），下載流程用它判斷查詢結果。"""
    messages: list[str] = []
    state = {"relogin": False}

    def handle_dialog(dialog: object) -> None:
        message = str(getattr(dialog, "message", "")).strip()
        if message:
            messages.append(message)
            print(f"\n[{account.area}] 藍新訊息：{message}", file=sys.stderr)
            if "MEM50012" in message or "登入已失效" in message:
                state["relogin"] = True
        accept_dialog(dialog)

    def show_login_response(response: object) -> None:
        if "company_login_check" in str(getattr(response, "url", "")):
            print(f"[{account.area}] 藍新已接收登入資料（HTTP {getattr(response, 'status', '?')}）")

    replace_listener(page, "dialog", handle_dialog)
    replace_listener(page, "response", show_login_response)

    if "newebpay.com" in (page.url or "") and not on_login_page(page):
        # 接續目前畫面：已登入這區帳號就不用再輸入驗證碼
        if is_expected_member(page, account):
            print(f"[{account.area}] 沿用目前藍新登入狀態（{account.account}）。")
            return messages
        print(f"[{account.area}] 目前登入的藍新帳號（{logged_in_member(page, 1_000) or '讀不到'}）不是{account.area}，先登出再登入。")
        logout(page, account.area)

    page.goto(LOGIN_URL, wait_until="domcontentloaded")
    fill_enterprise_login(page, account)

    deadline = time.monotonic() + timeout
    unexpected_since: float | None = None
    while time.monotonic() < deadline:
        # 失效訊息的優先度高於網址；藍新可能先短暫進後台，再彈出 MEM50012。
        if state["relogin"]:
            state["relogin"] = False
            if not on_login_page(page):
                page.goto(LOGIN_URL, wait_until="domcontentloaded")
            fill_enterprise_login(page, account, message="舊登入已失效，帳密已重新填入；請輸入新的驗證碼")
            page.wait_for_timeout(500)
            continue

        url = page.url or ""
        # 只有真正進入會員後台才算成功；首頁或錯誤頁不能視為已登入。
        if any(path in url for path in MEMBER_PATHS):
            page.wait_for_timeout(500)
            if state["relogin"]:
                continue
            check_member_after_login(page, account)
            return messages

        if not on_login_page(page):
            if unexpected_since is None:
                unexpected_since = time.monotonic()
            elif time.monotonic() - unexpected_since >= 2:
                unexpected_since = None
                page.goto(LOGIN_URL, wait_until="domcontentloaded")
                fill_enterprise_login(page, account, message="尚未成功進入後台，已回登入頁；請輸入新的驗證碼")
            page.wait_for_timeout(500)
            continue
        unexpected_since = None

        # 驗證碼錯誤會被退回登入頁並清空欄位：重新預填並再提醒一次
        company_id = visible_login_field(page, COMPANY_SELECTORS)
        if company_id is not None and not company_id.input_value().strip():
            detail = f"（{messages[-1]}）" if messages else ""
            fill_enterprise_login(page, account, message=f"登入未成功{detail}，帳密已重新填入；請輸入新的驗證碼")
        page.wait_for_timeout(500)

    detail = f"；最後訊息：{messages[-1]}" if messages else ""
    raise RuntimeError(f"{account.area} 等待藍新登入逾時，目前頁面：{page.url}{detail}")
