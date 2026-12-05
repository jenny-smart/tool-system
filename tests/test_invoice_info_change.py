"""清潔異動發票異動（鯨躍 invoiceadjust.jsp）：依 J／K 欄判斷按哪個按鈕及預填內容。"""
from tools.invoice_center import invoice_info_change as change


def test_amount_fields_split_tax():
    assert change.amount_fields(4800) == {"應稅銷售額": "4571", "稅額": "229", "總計": "4800"}
    assert change.amount_fields(9000) == {"應稅銷售額": "8571", "稅額": "429", "總計": "9000"}


def test_plan_change_picks_button():
    assert change.plan_change("異動發票--刪除發票地址") == {"button": change.BUTTON_INFO, "fill": {"買家地址": ""}}
    assert change.plan_change("買家Email改為 a@b.com")["button"] == change.BUTTON_INFO
    tax = change.plan_change("統編改 70395239 微晶生物科技股份有限公司")
    assert tax == {"button": change.BUTTON_TAX_ID,
                   "fill": {"買家統編": "70395239", "買家名稱": "微晶生物科技股份有限公司"}}
    assert change.plan_change("抬頭寫錯")["button"] == change.BUTTON_TAX_ID
    amount = change.plan_change("原發票開立折讓單，重新開立修正發票金額$9,000")
    assert amount == {"button": change.BUTTON_AMOUNT, "fill": change.amount_fields(9000)}
    assert change.plan_change("改金額") == {"button": change.BUTTON_AMOUNT, "fill": {}}
    assert change.plan_change("其他") == {"button": "", "fill": {}}


def test_done_updates_marks_processed_and_fills_o():
    """2026-12 Jenny：發票異動完成 → B＝已處理發票；O 空白填原發票號碼，已有值不覆蓋。"""
    blank = [["header"], [""] * 24]
    assert change.done_updates(blank, 2, "HR60355446") == [
        {"range": "B2", "values": [["已處理發票"]]}, {"range": "O2", "values": [["HR60355446"]]}]
    filled = [["header"], [""] * 14 + ["CD12345678"]]
    assert change.done_updates(filled, 2, "HR60355446") == [{"range": "B2", "values": [["已處理發票"]]}]


def test_changed_ok_compares_saved_values():
    """2026-12 Jenny：自動儲存後重查核對：清空要是空白、金額比數字、文字要相同。"""
    assert change.changed_ok("", "") and not change.changed_ok("", "台北市大安區")
    assert change.changed_ok("9000", "9,000") and not change.changed_ok("9000", "4,800")
    assert change.changed_ok("微晶生物科技股份有限公司", " 微晶生物科技股份有限公司 ")
