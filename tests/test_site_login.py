"""五個網站登入共用模組（tools/common/site_login）：驗證碼欄位要拿到游標、要跳提醒。"""
from pathlib import Path
from types import SimpleNamespace

import pytest

captcha = pytest.importorskip("tools.common.site_login.captcha")

NEWEBPAY_HTML = """
<div id="per_login" style="display:none"><form><input class="MoPerId"><input type="password">
  <input name="captcha" placeholder="輸入驗證碼"></form></div>
<div id="com_login"><form>
  <input class="MoComUbn" name="LoginUBN"><input class="MoComId" name="LoginID">
  <input type="password" class="MoComPwd" name="LoginPWD">
  <div><input name="ComVerifyCode" placeholder="輸入驗證碼"><img></div>
  <a href="#">忘記密碼</a><button type="button">企業會員登入</button></form></div>
"""

EI_HTML = """
<form><input id="userid"><input id="pwd" type="password"><input id="code1" maxlength="4"><img>
<input type="submit" value="登入"></form><input id="search" placeholder="搜尋">
"""


@pytest.fixture()
def browser_page():
    sync_api = pytest.importorskip("playwright.sync_api")
    try:
        playwright = sync_api.sync_playwright().start()
        browser = playwright.chromium.launch()
    except Exception as exc:  # 沒有安裝 Chromium 就略過
        pytest.skip(f"無法啟動 Chromium：{exc}")
    page = browser.new_page()
    yield page
    browser.close()
    playwright.stop()


def test_newebpay_fill_puts_cursor_on_enterprise_captcha(browser_page, monkeypatch):
    nb = pytest.importorskip("tools.common.site_login.newebpay")
    notices = []
    monkeypatch.setattr(captcha, "notify", lambda title, message: notices.append(title))
    monkeypatch.setattr(captcha, "raise_window", lambda page: None)
    browser_page.set_content(NEWEBPAY_HTML)
    monkeypatch.setattr(nb, "prepare_enterprise_login", lambda page: (
        page.locator(".MoComUbn"), page.locator(".MoComId"), page.locator(".MoComPwd")))
    account = SimpleNamespace(area="台北", company_id="42945846", account="lemon46", password="pw")
    nb.fill_enterprise_login(browser_page, account)
    assert browser_page.evaluate("document.activeElement.name") == "ComVerifyCode"
    assert notices == ["藍新（台北） 請輸入驗證碼"]


def test_captcha_without_hint_uses_next_field_in_form(browser_page):
    browser_page.set_content(EI_HTML)
    assert captcha.focus_captcha(browser_page.locator("#pwd"), browser_page)
    assert browser_page.evaluate("document.activeElement.id") == "code1"


def test_known_selector_wins(browser_page):
    browser_page.set_content(EI_HTML)
    assert captcha.focus_captcha(None, browser_page, ("#search",))
    assert browser_page.evaluate("document.activeElement.id") == "search"


def test_prompt_captcha_never_raises():
    broken = SimpleNamespace(context=None, bring_to_front=lambda: (_ for _ in ()).throw(RuntimeError("x")))
    captcha.prompt_captcha(broken, "藍新", "台北")  # 視窗／通知失敗都只略過


def test_features_call_shared_modules():
    root = Path(__file__).resolve().parents[1]
    expected = {
        "tools/newebpay/download_reports.py": "site_login.newebpay",
        "tools/newebpay/invoice_amounts.py": "site_login.newebpay",
        "tools/newebpay/login_only.py": "site_login.newebpay",
        "tools/newebpay/month_close.py": "site_login import newebpay",
        "tools/invoice_center/prize_update.py": "site_login.cetustek",
        "tools/invoice_center/paper_update.py": "site_login.cetustek",
        "tools/invoice_center/allowance_create.py": "site_login.cetustek",
        "tools/bank_statement/fubon_agent.py": "site_login import fubon",
        "tools/bank_statement/fubon_payment_request.py": "site_login.fubon",
        "tools/bank_statement/yuanta_agent.py": "site_login.yuanta",
        "tools/bank_statement/login_only.py": "site_login.yuanta",
        "tools/lemon_backend/stored_value_adjustment.py": "site_login.lemon_backend",
    }
    for name, marker in expected.items():
        assert marker in (root / name).read_text(encoding="utf-8"), name
