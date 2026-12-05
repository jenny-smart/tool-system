"""清潔異動「發票異動」：改發票（資料、地址、統編、金額…）只要和三聯無關 →
登入鯨躍 → 電子發票作業 > 發票異動（invoiceadjust.jsp）→ 輸入原發票號碼（當期）搜尋 →
依 J／K 欄內容按對應按鈕並預填，預填好就自動按「儲存」並重查核對（2026-12 Jenny），
預填不完整、鯨躍回錯誤或核對不符才停在視窗讓人工處理：
  - 改統編／公司名稱（抬頭）→「變更統編、名稱」：預填 8 碼統編、公司名稱
  - 改金額 →「變更發票金額」：預填 總計、應稅銷售額（總計/1.05 四捨五入）、稅額（總計−銷售額）
  - 其他（地址、Email、電話、備註…）→「變更發票資料」：刪除地址時清空買家地址
  看不出要改什麼就停在發票資料畫面，由人工選按鈕。
鯨躍限制：只有當期發票能異動（申報到期日前一日為止），查不到就停在搜尋畫面。

2026-12 Jenny：預設停在發票異動畫面。人工處理好後關掉這個分頁＝完成；逾時未關視為未完成。
完成後清潔異動 B 欄改「已處理發票」；發票異動不會產生新發票（號碼不變），O 欄空白就填原發票號碼（X），
回寫系統才有發票號碼可寫。
"""
from __future__ import annotations

import argparse
import re
import time
from contextlib import ExitStack
from decimal import ROUND_HALF_UP, Decimal

from playwright.sync_api import Page, sync_playwright

from tools.invoice_center.cetustek_login_only import load_accounts
from tools.invoice_center.chrome_cdp import DEFAULT_CDP_URL, connect_existing_chrome
from tools.lemon_backend.stored_value_sheet import get_worksheet

INVOICE_ADJUST_URL = "https://www.ei.com.tw/InvoiceRent/invoiceadjust.jsp"
INVOICE_RE = re.compile(r"[A-Z]{2}\d{8}")
MANUAL_TIMEOUT = 20 * 60

BUTTON_TAX_ID = "變更統編、名稱"
BUTTON_INFO = "變更發票資料"
BUTTON_AMOUNT = "變更發票金額"

_ADDRESS_DELETE_RE = re.compile(r"地址\s*(?:要|需|請)?\s*(?:刪除|移除|拿掉|不要)|(?:刪除|移除|拿掉)\s*(?:發票)?\s*地址")
_AMOUNT_RE = re.compile(r"(?:金額|總計|總額|含稅)[^\d$]{0,8}\$?\s*([\d,]+)")
_TAX_ID_HINT_RE = re.compile(r"統編|統一編號|抬頭|公司名稱|買方名稱|買家名稱")


def _cell(row: list, index: int) -> str:
    return str(row[index]).strip() if index < len(row) else ""


def row_info(values: list[list], sheet_row: int) -> dict:
    row = values[sheet_row - 1] if 0 < sheet_row <= len(values) else []
    return {"sheet_row": sheet_row, "order_no": _cell(row, 6), "customer": _cell(row, 7),
            "note": " ".join(x for x in (_cell(row, 9), _cell(row, 10)) if x), "invoice": _cell(row, 23).upper()}


def done_updates(values: list[list], sheet_row: int, invoice_no: str) -> list[dict]:
    """發票異動完成 → B＝已處理發票；O 空白時填原發票號碼（發票異動不換號碼）。"""
    row = values[sheet_row - 1] if 0 < sheet_row <= len(values) else []
    updates = [{"range": f"B{sheet_row}", "values": [["已處理發票"]]}]
    if not _cell(row, 14):
        updates.append({"range": f"O{sheet_row}", "values": [[invoice_no]]})
    return updates


def amount_fields(total: int) -> dict[str, str]:
    """總計 → 應稅銷售額、稅額、總計（稅率 5%，各欄整數，銷售額＋稅額＝總計）。"""
    sales = int((Decimal(total) / Decimal("1.05")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return {"應稅銷售額": str(sales), "稅額": str(total - sales), "總計": str(total)}


def plan_change(text: str) -> dict:
    """J／K 欄內容 → 要按的按鈕及預填欄位。button 空白＝看不出來，停在發票資料畫面讓人工選。"""
    text = str(text or "")
    if _TAX_ID_HINT_RE.search(text):
        from tools.invoice_center.triplicate import _buyer_anywhere, _buyer_from_labels

        fill: dict[str, str] = {}
        found = _buyer_from_labels(text) or _buyer_anywhere(text)
        if found:
            tax_id, name = found
            fill["買家統編"] = tax_id
            name = re.split(r"\s*[/／，,；;]\s*|地址", str(name))[0].strip()
            if name:
                fill["買家名稱"] = name
        return {"button": BUTTON_TAX_ID, "fill": fill}
    amounts = list(dict.fromkeys(int(a.replace(",", "")) for a in _AMOUNT_RE.findall(text)))
    if amounts or re.search(r"改\s*金額|修正.*金額|金額.*(?:錯|改|修正)", text):
        return {"button": BUTTON_AMOUNT, "fill": amount_fields(amounts[-1]) if len(amounts) == 1 else {}}
    if _ADDRESS_DELETE_RE.search(text):
        return {"button": BUTTON_INFO, "fill": {"買家地址": ""}}
    if re.search(r"地址|Email|E-mail|信箱|電話|備註|名稱", text, re.I):
        return {"button": BUTTON_INFO, "fill": {}}
    return {"button": "", "fill": {}}


def _visible_input_in_row(page: Page, label: str):
    """視窗裡標籤為 label 的那一列的輸入框（只認看得到的、標籤完全相同的列）。"""
    rows = page.locator("tr").filter(has=page.locator("th, td", has_text=re.compile(rf"^\s*{re.escape(label)}")))
    for index in range(rows.count() - 1, -1, -1):  # 視窗在頁面後面，從後面找
        row = rows.nth(index)
        if not row.is_visible():
            continue
        field = row.locator("input[type='text'], input:not([type]), textarea")
        if field.count() and field.first.is_visible():
            return field.first
    return None


def _click_text(page: Page, label: str) -> bool:
    """點看得到的按鈕／連結；鯨躍按鈕不一定是 <a>/<button>（可能是帶 onclick 的 span/div），
    最後改用文字找最小的元素點（點到內層文字也會觸發外層 onclick）。"""
    for controls in (page.get_by_role("button", name=label), page.get_by_role("link", name=label),
                     page.locator("a, button, input[type='button'], input[type='submit'], [onclick]").filter(has_text=label),
                     page.get_by_text(label)):
        for index in range(controls.count()):
            control = controls.nth(index)
            try:
                if control.is_visible():
                    control.click()
                    return True
            except Exception:
                continue
    return False


def _search(page: Page, invoice_no: str) -> bool:
    page.goto(INVOICE_ADJUST_URL, wait_until="domcontentloaded")
    field = _visible_input_in_row(page, "發票號碼")
    if field is None:
        return False
    field.fill(invoice_no)
    if not _click_text(page, "搜尋"):
        field.press("Enter")
    # 查到＝結果表格出現一格內容剛好是這張發票號碼且看得到（不要用「發票資料」字樣判斷：
    # 頁面上第一個「發票資料」可能是隱藏元素，會一直等不到而誤判查不到）
    try:
        page.wait_for_function(
            """inv => Array.from(document.querySelectorAll('td')).some(
                   td => td.innerText.trim() === inv && td.offsetParent !== null)""",
            arg=invoice_no, timeout=15_000)
        return True
    except Exception:
        return False


def _apply(page: Page, change: dict) -> tuple[list[str], bool]:
    """按對應按鈕並預填；回傳 (預填結果說明, 是否全部填好可自動儲存)。"""
    if not change["button"]:
        return [], False
    if not _click_text(page, change["button"]):
        return [f"找不到「{change['button']}」按鈕，請自行點選"], False
    page.wait_for_timeout(800)
    done, ok = [], bool(change["fill"])
    for label, value in change["fill"].items():
        field = _visible_input_in_row(page, label)
        if field is None:
            done.append(f"找不到「{label}」欄位，請自行填寫{f'：{value}' if value else ''}")
            ok = False
            continue
        field.fill(value)
        done.append(f"{label}已{'清空' if value == '' else f'填入 {value}'}")
    return done, ok


# 視窗欄位（買家…）→ 發票資料表格欄位（買方…），儲存後重查核對用
RESULT_LABELS = {"買家地址": "買方地址", "買家統編": "買方統編", "買家名稱": "買方名稱", "總計": "總計"}


def result_value(page: Page, label: str) -> str:
    """發票資料表格裡 label 那一格右邊的內容（看得到的那一個）。"""
    return str(page.evaluate(
        """label => {
             for (const cell of document.querySelectorAll('th, td')) {
               if (cell.innerText.trim() !== label || cell.offsetParent === null) continue;
               const next = cell.nextElementSibling;
               if (next && !next.querySelector('input')) return next.innerText.trim();
             }
             return null;
           }""", label) or "")


def changed_ok(expected: str, actual: str) -> bool:
    digits = lambda text: re.sub(r"[^\d]", "", str(text))  # noqa: E731
    if expected == "":
        return actual.strip() == ""
    if re.fullmatch(r"[\d,]+", expected):
        return digits(expected) == digits(actual)
    return expected.strip() == actual.strip()


def _save(page: Page, messages: list[str]) -> str:
    """按視窗的「儲存」，接受確認視窗；回傳錯誤說明（空字串＝沒看到錯誤）。"""
    if not _click_text(page, "儲存"):
        return "找不到「儲存」按鈕"
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        for selector in ("#alertify-ok", ".swal2-confirm", ".sweet-alert button.confirm", ".ajs-ok"):
            button = page.locator(selector).first
            try:
                if button.count() and button.is_visible():
                    button.click(timeout=1000)
            except Exception:
                pass
        if any(re.search(r"失敗|錯誤|不可|不得|不存在|請輸入|請檢查", m) for m in messages):
            return "鯨躍訊息：" + "／".join(messages)
        if any("成功" in m for m in messages):
            return ""
        page.wait_for_timeout(500)
    return ""


def _save_and_verify(page: Page, invoice_no: str, change: dict) -> str:
    """自動儲存後重查這張發票，核對欄位已改好；回傳錯誤說明（空字串＝確認改好了）。"""
    messages: list[str] = []

    def on_dialog(dialog) -> None:
        messages.append(str(dialog.message or "").strip())
        dialog.accept()

    page.on("dialog", on_dialog)
    try:
        error = _save(page, messages)
        if error:
            return error
        if not _search(page, invoice_no):
            return "儲存後重查不到這張發票"
        wrong = []
        for label, expected in change["fill"].items():
            result_label = RESULT_LABELS.get(label)
            if not result_label:
                continue
            actual = result_value(page, result_label)
            if not changed_ok(expected, actual):
                wrong.append(f"{result_label}＝{actual or '（空白）'}（應為 {expected or '空白'}）")
        return ("儲存後核對不符：" + "；".join(wrong)) if wrong else ""
    finally:
        page.remove_listener("dialog", on_dialog)


def _wait_closed(page: Page, label: str) -> bool:
    deadline = time.monotonic() + MANUAL_TIMEOUT
    while time.monotonic() < deadline:
        if page.is_closed():
            return True
        try:
            page.wait_for_timeout(1_000)
        except Exception:
            return page.is_closed()
    print(f"❌ {label} 等候人工處理發票異動逾時（{MANUAL_TIMEOUT // 60} 分鐘），視為未完成", flush=True)
    return False


def run(area: str, cdp_url: str, selected_rows: set[int]) -> int:
    worksheet = get_worksheet(area)
    values = worksheet.get_all_values()
    items = [row_info(values, n) for n in sorted(selected_rows)]
    bad = [i for i in items if not INVOICE_RE.fullmatch(i["invoice"])]
    if bad:
        raise ValueError("X 欄原發票號碼空白或格式不對：第 " + "、".join(str(i["sheet_row"]) for i in bad) + " 列")
    accounts = load_accounts(None)
    failed = False
    with sync_playwright() as playwright, ExitStack() as cleanup:
        _browser, context = connect_existing_chrome(playwright, cdp_url)
        from tools.common.site_login.cetustek import logout_quietly, open_ei_page

        login_page = open_ei_page(context, area, accounts)[0]
        cleanup.callback(logout_quietly, login_page, area)  # 整合執行中會保留登入，做完統一登出
        for item in items:
            label = f"第 {item['sheet_row']} 列 {item['order_no']} {item['customer']}"
            page = context.new_page()  # 另開分頁：人工改完關掉這個分頁＝完成，不影響登入分頁
            page.bring_to_front()
            change = plan_change(item["note"])
            ready = False
            if _search(page, item["invoice"]):
                steps, ready = _apply(page, change)
                where = (f"已開「{change['button']}」" + (f"（{'；'.join(steps)}）" if steps else "")
                         if change["button"] else "已查出發票，看不出要改什麼，請自行選「變更統編、名稱／變更發票資料／變更發票金額」")
            else:
                where = (f"查不到 {item['invoice']}（只有當期發票能異動），已停在發票異動頁，"
                         "請確認發票號碼或改用折讓重開")
            if ready:
                # 2026-12 Jenny：預填好就自動按「儲存」，重查核對改好了才算完成
                print(f"💾 {label}｜原發票 {item['invoice']}｜{where}，自動儲存…", flush=True)
                error = _save_and_verify(page, item["invoice"], change)
                if not error:
                    current = worksheet.get_all_values()
                    worksheet.batch_update(done_updates(current, item["sheet_row"], item["invoice"]),
                                           value_input_option="USER_ENTERED")
                    print(f"✅ {label}：已儲存並核對無誤；B 欄改「已處理發票」", flush=True)
                    page.close()
                    continue
                where = f"自動儲存未完成（{error}），請在畫面上確認處理"
            print(f"⏸ {label}｜原發票 {item['invoice']}｜{where}\n"
                  f"　要處理：{item['note'] or '（J／K 欄空白）'}\n"
                  f"　請確認後按「儲存」，完成後關掉這個分頁＝完成（{MANUAL_TIMEOUT // 60} 分鐘內）", flush=True)
            if _wait_closed(page, label):
                current = worksheet.get_all_values()  # 等候期間可能有人改過，回寫前重讀
                worksheet.batch_update(done_updates(current, item["sheet_row"], item["invoice"]),
                                       value_input_option="USER_ENTERED")
                print(f"✅ {label}：已關閉分頁，視為發票異動處理完成；B 欄改「已處理發票」", flush=True)
            else:
                failed = True
                break
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="清潔異動發票異動：查原發票、按對應按鈕預填後停在鯨躍畫面人工儲存")
    parser.add_argument("--area", required=True)
    parser.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    parser.add_argument("--rows", required=True)
    args = parser.parse_args()
    return run(args.area, args.cdp_url, {int(v) for v in args.rows.split(",") if v.strip().isdigit()})


if __name__ == "__main__":
    raise SystemExit(main())
