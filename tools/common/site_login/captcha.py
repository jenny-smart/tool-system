"""需要人工輸入驗證碼時的共用處理（2026-12-02 Jenny）。

所有網站（藍新、鯨躍、富邦、元大）預填完帳密、等人輸入驗證碼前都呼叫 prompt_captcha()：
  1. 游標直接放到驗證碼欄位（不用再自己點）
  2. 把登入的 Chrome 視窗拉到最前面（最小化也會還原）
  3. Mac 跳通知＋提示音，人不在電腦前也知道要輸入驗證碼
任何一步失敗都只略過，不影響登入流程。
"""
from __future__ import annotations

import subprocess
import sys
from typing import Any, Iterable

# 驗證碼欄位的特徵（placeholder／name／id／class／aria-label）
CAPTCHA_HINT = r"驗證碼|captcha|verify|vcode|checkcode|chkcode|pictcode|authcode|validate"

_FOCUS_JS = """
(anchor, args) => {
  const [hint, extra] = args;
  const re = new RegExp(hint, 'i');
  const visible = el => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const textual = el => !['hidden','password','checkbox','radio','submit','button','image','file']
    .includes((el.type || 'text').toLowerCase()) && !el.disabled && !el.readOnly;
  const describe = el => [el.placeholder, el.name, el.id, el.className, el.getAttribute('aria-label'), el.title]
    .filter(Boolean).join(' ');
  const doc = anchor ? anchor.ownerDocument : document;
  let target = null;
  for (const sel of extra) {
    try { target = [...doc.querySelectorAll(sel)].find(visible); } catch (_) {}
    if (target) break;
  }
  if (!target) {
    const scopes = [];
    if (anchor) {
      for (let node = anchor.parentElement; node; node = node.parentElement) {
        scopes.push(node);
        if (node.tagName === 'FORM') break;
      }
    }
    scopes.push(doc.body || doc.documentElement);
    for (const scope of scopes) {
      const inputs = [...scope.querySelectorAll('input')].filter(el => visible(el) && textual(el) && el !== anchor);
      const after = anchor ? inputs.filter(el => anchor.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) : inputs;
      target = after.find(el => re.test(describe(el))) || inputs.find(el => re.test(describe(el)));
      if (!target && anchor && scope.tagName === 'FORM') target = after[0];
      if (target) break;
    }
  }
  if (!target) return '';
  try { target.scrollIntoView({block: 'center'}); } catch (_) {}
  target.focus();
  try { target.select(); } catch (_) {}
  return describe(target) || 'input';
}
"""


def focus_captcha(anchor: Any = None, page: Any = None, selectors: Iterable[str] = ()) -> bool:
    """游標移到驗證碼欄位。anchor＝密碼欄位 Locator（找它之後、同一個表單裡的驗證碼欄位）；
    沒有 anchor 時在 page 整頁找。selectors 是已知的驗證碼欄位選擇器，優先使用。"""
    args = [CAPTCHA_HINT, list(selectors)]
    try:
        if anchor is not None:
            found = anchor.evaluate(_FOCUS_JS, args)
        elif page is not None:
            found = page.evaluate(f"(args) => ({_FOCUS_JS})(null, args)", args)
        else:
            return False
        return bool(found)
    except Exception:
        return False


def _browser_pid(page: Any) -> int | None:
    try:
        session = page.context.browser.new_browser_cdp_session()
        info = session.send("SystemInfo.getProcessInfo")
        for process in info.get("processInfo", []):
            if process.get("type") == "browser":
                return int(process["id"])
    except Exception:
        return None
    return None


def raise_window(page: Any) -> None:
    """把這個分頁所在的 Chrome 視窗拉到最前面（最小化先還原）。"""
    if page is None:
        return
    try:
        session = page.context.new_cdp_session(page)
        window = session.send("Browser.getWindowForTarget")
        session.send("Browser.setWindowBounds", {"windowId": window["windowId"], "bounds": {"windowState": "normal"}})
    except Exception:
        pass
    try:
        page.bring_to_front()
    except Exception:
        pass
    if sys.platform != "darwin":
        return
    pid = _browser_pid(page)
    script = (f'tell application "System Events" to set frontmost of (first process whose unix id is {pid}) to true'
              if pid else 'tell application "Google Chrome" to activate')
    try:
        subprocess.run(["osascript", "-e", script], check=False, timeout=5,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def _applescript_text(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def notify(title: str, message: str) -> None:
    """Mac 通知＋提示音（不搶走鍵盤焦點，游標留在驗證碼欄位）。"""
    if sys.platform != "darwin":
        return
    script = (f"display notification {_applescript_text(message)} with title {_applescript_text(title)}"
              ' sound name "Glass"')
    try:
        subprocess.Popen(["osascript", "-e", script], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def prompt_captcha(page: Any, site: str, area: str = "", *, anchor: Any = None,
                   selectors: Iterable[str] = (), message: str = "", focus: bool = True) -> None:
    """預填完帳密後呼叫：游標到驗證碼欄位、視窗拉到最前面、Mac 通知。
    focus=False 給已經自己把游標放到驗證碼欄位的流程（例如富邦安全鍵盤）。"""
    selectors = tuple(selectors)
    if focus:
        focus_captcha(anchor, page, selectors)
    raise_window(page)
    if focus:  # 視窗切到前景後再放一次，確保游標在驗證碼欄位
        focus_captcha(anchor, page, selectors)
    label = f"{site}（{area}）" if area else site
    text = message or "帳密已預填，請在跳出的 Chrome 視窗輸入驗證碼並登入"
    print(f"🔔 [{label}] {text}", flush=True)
    notify(f"{label} 請輸入驗證碼", text)


def prompt_native(site: str, area: str = "", message: str = "") -> None:
    """用 AppleScript 直接控制一般 Chrome 的流程（富邦／元大 native）：視窗已由 AppleScript 拉到前面、
    游標已在驗證碼欄位，這裡只負責 Mac 通知。"""
    label = f"{site}（{area}）" if area else site
    text = message or "帳密已預填，請在 Chrome 輸入驗證碼並登入"
    print(f"🔔 [{label}] {text}", flush=True)
    notify(f"{label} 請輸入驗證碼", text)
