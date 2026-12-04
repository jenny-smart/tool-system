"""清潔異動整合執行：盤點規則、補公式、排任務順序、回寫紀錄。"""
from datetime import date
from unittest.mock import MagicMock

from tools.finance_management import change_order_batch as batch

LETTERS = "A B C D E F G H I J K L M N O P Q R S T U V W X Y Z AA AB AC AD AE AF".split()


def row(**cells):
    values = [""] * len(LETTERS)
    cells.setdefault("E", "2026/10/16")
    cells.setdefault("G", "LC001")
    cells.setdefault("K", "異動備註")  # 2026-12-02：回寫系統要有 K 欄
    for key, value in cells.items():
        values[LETTERS.index(key)] = value
    return values


def plan(region="台北", **cells):
    return batch.plan_row(region, 10, row(**cells))


def test_before_cutoff_and_synced_rows_are_skipped():
    assert plan(B="待退款", E="2026/10/15") is None
    assert plan(B="已退款", AE="更新系統（B欄：已退款）") is None
    assert plan(B="異動不處理") is None


def test_done_rows_need_sync_until_marker_matches():
    assert plan(R="信用卡", B="已退款", S="1000", AC="2026/10/22")["actions"] == ["sync"]
    assert plan(R="信用卡", B="已收款", M="2026/10/17", N="500", O="AB12345678", AA="2026/10/19", AE="更新系統（B欄：待收款）")["actions"] == ["sync"]
    assert plan(R="信用卡", B="已處理發票", O="AB12345678", AE="建立異動")["actions"] == ["sync"]


def test_pending_refund_atm_and_credit():
    item = plan(B="待退款", X="AB12345678", Z="952", S="1000", T="985", R="ATM", P="700", Q="123")
    assert item["actions"] == ["allowance", "atm_refund"] and item["missing"] == []
    assert plan(B="待退款", X="AB1", Z="952", S="1000", R="信用卡")["actions"] == ["allowance", "credit_refund"]
    item = plan("桃園", B="待退款", X="AB1", Z="952", S="1000", R="ATM", P="700", Q="1")
    assert item["actions"] == ["allowance"] and "桃園 ATM 退款需人工" in item["manual"]
    item = plan(B="待退款", S="1000", R="現金", AB="X1", AC="2026/09/20")
    assert item["actions"] == ["sync"] and item["target_status"] == "已退款"
    assert plan(B="待退款", X="AB1", Z="952", S="1000", R="現金")["manual"] == ["付款方式「現金」退款需人工"]


def test_missing_data_is_not_ready_and_blocks_actions():
    # ATM 缺 P／Q：仍先開折讓單，不退款（每日檢查照樣提醒缺帳號）
    item = plan(B="待退款", X="AB1", Z="952", S="1000", R="ATM")
    assert item["missing"] == ["缺退款銀行代碼／帳號（P／Q）"] and item["actions"] == ["allowance"]
    item = plan(B="待退款", X="AB1", Z="952", R="ATM")  # 還缺 S：全部不做
    assert item["actions"] == [] and "缺退款金額（S）" in item["missing"]
    item = plan(B="待退款", AB="AL1", S="1000", R="ATM")  # 折讓單已開、只缺帳號：先回寫折讓單
    assert item["actions"] == ["sync"] and item["missing"] == ["缺退款銀行代碼／帳號（P／Q）"]
    assert plan(B="待退款", S="1000", R="信用卡")["missing"] == ["缺原發票號碼（X）"]
    assert plan(B="待退款", X="AB1", R="信用卡")["missing"] == ["缺退款金額（S）", "缺未稅金額（Z）"]
    assert plan(B="待退款", X="AB1", Z="952", S="1000")["missing"] == ["缺付款方式（R）"]


def test_pending_charge_invoice_does_not_wait_for_payment():
    # 客人還沒付款也先開發票，但每日檢查仍要提醒收款
    item = plan(R="信用卡", B="待收款")
    assert item["missing"] == ["客人尚未付款（M 收款時間空白）"] and item["actions"] == ["invoice"]
    item = plan(R="信用卡", B="待收款", M="2026/09/20")
    assert item["missing"] == ["缺收款金額（N）"] and item["actions"] == ["invoice"]
    item = plan(R="信用卡", B="待收款", O="AB1", AA="2026/10/29")
    assert item["actions"] == ["sync"] and item["missing"] == ["客人尚未付款（M 收款時間空白）"] and item["manual"] == []
    item = plan(R="信用卡", B="待收款", M="2026/09/20", N="500")
    assert item["missing"] == [] and item["manual"] == [] and item["actions"] == ["invoice"]
    assert plan(R="信用卡", B="待收款", M="2026/09/20", N="500", O="AB1", AA="2026/10/19")["actions"] == ["sync"]
    # 2026-12-02：AA 發票開立時間空白不回寫（回寫欄位要齊）
    item = plan(R="信用卡", B="待收款", M="2026/09/20", N="500", O="AB1")
    assert item["actions"] == [] and "AA" in item["manual"][0]
    assert "回寫系統缺：AA 發票開立時間" in item["missing"]


def test_stored_value_and_invoice_rows():
    assert plan(B="待扣儲值金", N="500")["actions"] == ["stored_value"]
    assert plan(B="待返儲值金", S="")["missing"] == ["缺儲值金金額（S）"]
    fare = plan(B="待處理發票", C="車馬費發票", J="2026/11/03 車馬費 $300")
    assert fare["actions"] == ["invoice"] and fare["amount"] == "300" and not fare["manual"]
    assert plan(B="待處理發票", C="車馬費發票", J="500")["amount"] == "500"
    assert plan(B="待處理發票", C="車馬費發票", J="車馬費發票$200")["amount"] == "200"  # 2026-11-05 台北 343 列
    assert plan(B="待處理發票", C="車馬費發票", J="車馬費：1,200")["amount"] == "1200"
    assert plan(B="待處理發票", C="車馬費發票")["missing"][0].startswith("J 欄找不到車馬費金額")
    # 二聯改三聯：資料齊全直接執行，不再需人工
    tri = plan(B="待處理發票", C="異動發票", K="改三聯\n12345678 檸檬清潔有限公司", X="AB12345678", Y="二聯式")
    assert tri["actions"] == ["triplicate"] and not tri["manual"] and not tri["missing"]
    # 2026-12：和三聯無關的改發票 → 停在鯨躍發票異動畫面；沒有原發票號碼列未備妥
    assert plan(B="待處理發票", C="異動發票", K="改金額")["missing"] == ["缺原發票號碼（X），無法到鯨躍發票異動"]
    assert plan(B="待處理發票", C="異動發票", K="改金額", X="AB12345678")["actions"] == ["invoice_info"]
    assert "X 欄" in plan(B="待處理發票", C="二聯改三聯", K="12345678 檸檬清潔有限公司", X="", Y="二聯式")["missing"][0]
    assert plan(B="待處理發票", C="其他")["missing"] == ["缺原發票號碼（X），無法到鯨躍發票異動"]


def test_run_triplicates_runs_each_row_and_stops_on_failure():
    calls = []
    plans = {"5": {"p": 5}, "6": {"p": 6}}
    assert batch.run_triplicates("台北", [5, 6], plans, "cdp", run=lambda cmd: calls.append(cmd) or 0) == 0
    assert len(calls) == 2 and "--plan" in calls[0]
    calls.clear()
    assert batch.run_triplicates("台北", [5, 6], plans, "cdp", run=lambda cmd: calls.append(cmd) or 3) == 3
    assert len(calls) == 1
    assert batch.run_triplicates("台北", [7], plans, "cdp", run=lambda cmd: 0) == 1


def test_formula_fixes_only_fill_blank_cells():
    values = [["header"], row(B="待退款", S="1000"), row(B="待退款", S="1000", T="985", Z="952"),
              row(B="待退款", S="1000", E="2026/10/15"), row(B="待收款", S="1000")]
    updates = batch.formula_fixes(values)
    assert updates == [
        {"range": "Z2", "values": [["=S2/1.05"]]},
        {"range": "T2", "values": [['=IF(R2="ATM",IF(P2="012",S2,S2-15),0)']]},
    ]


def test_z_formula_when_not_formula_even_without_s():
    """2026-11 Jenny：待退款 Z 不是公式（空白或手打數字）就帶 =S{n}/1.05；S 還沒填也先帶。"""
    values = [["header"], row(B="待退款"), row(B="待退款", S="1000", T="985", Z="952"),
              row(B="待退款", S="1000", T="985", Z="952"), row(B="待收款")]
    z = [["Z"], [""], ["952"], ["=S4/1.05"], [""]]
    assert batch.formula_fixes(values, z) == [{"range": "Z2", "values": [["=S2/1.05"]]},
                                              {"range": "Z3", "values": [["=S3/1.05"]]}]


def test_queue_actions_one_task_with_per_region_plan():
    items = [
        {"region": "台中", "row": 5, "actions": ["allowance", "atm_refund"]},
        {"region": "台北", "row": 7, "actions": ["credit_refund"]},
        {"region": "台北", "row": 3, "actions": ["allowance"], "selected": ["allowance"]},
        {"region": "台北", "row": 9, "actions": ["stored_value"], "selected": []},
    ]
    created = []

    def create(action, params, created_by=""):
        created.append((action, params["plan"]))
        return {"task_id": "1"}

    batch.queue_actions(items, True, create, log=lambda *_: None)
    assert created == [("change_order.batch_run", [
        {"region": "台北", "steps": {"allowance": [3], "credit_refund": [7]}, "sync_rows": [3, 7, 9]},
        {"region": "台中", "steps": {"allowance": [5], "atm_refund": [5]}, "sync_rows": [5]},
    ])]


def test_record_text_lists_rows_by_region():
    title, body = batch.build_record_text(
        {"台北": {"done": [238, 389, 498], "failed": []}, "台中": {"done": [], "failed": [(12, "找不到訂單")]}},
        date(2026, 10, 20))
    assert title == "本日清潔異動已回寫：3 筆"
    assert "台北：3筆，列數：238，389，498" in body and "台中 失敗：第12列 找不到訂單" in body


def test_sync_region_only_touches_done_rows(monkeypatch):
    values = [["h"], row(R="信用卡", B="已退款", S="1000", AC="2026/10/22"), row(B="待退款"), row(B="已收款", AE="更新系統（B欄：已收款）"),
              row(R="信用卡", B="已扣儲值金", E="2026/10/15")]

    class WS:
        def get_all_values(self):
            return values

        def update_acell(self, cell, value):
            b_updates.append((cell, value))

    synced, marked, b_updates = [], [], []

    class CO:
        @staticmethod
        def get_worksheet(region):
            return WS()

        @staticmethod
        def sync_one_to_purchase_edit(item, session=None, ui_logger=None):
            synced.append(item["sheet_row"])

        @staticmethod
        def mark_sheet_row_done(region, row_no, status, ui_logger=None):
            marked.append((row_no, status))

    monkeypatch.setattr(batch, "_change_order", lambda: CO)
    monkeypatch.setattr(batch, "_login_session", lambda region, ui_logger=None: "session")
    result = batch.sync_region("台北", log=lambda *_: None)
    assert result == {"done": [2], "failed": []} and synced == [2] and marked == [(2, "已退款")]


def test_sync_respects_selected_rows(monkeypatch):
    calls = []
    monkeypatch.setattr(batch, "sync_region", lambda region, log, rows: calls.append((region, rows)) or {"done": [], "failed": []})
    monkeypatch.setattr(batch, "record_to_calendar", lambda *a, **k: None)
    batch.sync(["台北", "台中"], log=lambda *_: None, rows={"台北": [3]})
    assert calls == [("台北", {3}), ("台中", set())]


def test_already_processed_pending_rows_go_straight_to_sync():
    cases = [
        (dict(B="待退款", S="1000", AB="AL1", AC="2026/10/17", R="信用卡"), "已退款"),
        (dict(B="待收款", M="2026/10/17", N="500", O="AB12345678", AA="2026/10/19 10:00:00", R="ATM"), "已收款"),
        (dict(B="待扣儲值金", N="500", M="2026/10/17"), "已扣儲值金"),
        (dict(B="待返儲值金", S="300", AC="2026/10/17"), "已返儲值金"),
        (dict(B="待處理發票", C="車馬費發票", O="AB1"), "已處理發票"),
    ]
    for cells, target in cases:
        item = plan(**cells)
        assert item["actions"] == ["sync"] and item["target_status"] == target and item["missing"] == []
    assert plan(B="待退款", S="1000", AB="AL1", R="信用卡")["actions"] == ["credit_refund", "sync"]


def test_sync_region_sets_done_status_for_processed_pending_rows(monkeypatch):
    values = [["h"], row(R="信用卡", B="待收款", M="2026/10/17", N="500", O="AB1", AA="2026/10/19")]
    b_updates, synced, marked = [], [], []

    class WS:
        def get_all_values(self):
            return values

        def update_acell(self, cell, value):
            b_updates.append((cell, value))

    class CO:
        @staticmethod
        def get_worksheet(region):
            return WS()

        @staticmethod
        def sync_one_to_purchase_edit(item, session=None, ui_logger=None):
            synced.append(item["status"])

        @staticmethod
        def mark_sheet_row_done(region, row_no, status, ui_logger=None):
            marked.append((row_no, status))

    monkeypatch.setattr(batch, "_change_order", lambda: CO)
    monkeypatch.setattr(batch, "_login_session", lambda region, ui_logger=None: "session")
    assert batch.sync_region("台北", log=lambda *_: None) == {"done": [2], "failed": []}
    assert synced == ["已收款"] and b_updates == [("B2", "已收款")] and marked == [(2, "已收款")]


def test_refund_amount_shows_what_will_actually_be_refunded():
    # 信用卡：T 欄公式為 0，畫面要顯示 S（退款金額），不是 0
    assert plan(B="待退款", X="FP56436829", Z="1333.333", S="1400", T="0", R="信用卡")["amount"] == "1400"
    # ATM：顯示 T（扣手續費後實際匯出金額）
    assert plan(B="待退款", X="AB1", Z="952", S="1000", T="985", R="ATM", P="700", Q="1")["amount"] == "985"
    assert plan(B="待退款", X="AB1", Z="952", S="1000", R="ATM", P="700", Q="1")["amount"] == "1000"


def test_queue_actions_prepares_invoice_payloads_without_extra_tasks():
    items = [
        {"region": "台北", "row": 4, "actions": ["allowance"]},
        {"region": "台北", "row": 320, "actions": ["invoice"]},
        {"region": "台中", "row": 8, "actions": ["invoice"]},
    ]
    created, prepared = [], []

    def prepare(region, rows):
        prepared.append((region, rows))
        if region == "台中":
            raise ValueError("已不是待開立發票")

    batch.queue_actions(items, False, lambda action, params, created_by="": created.append(params["plan"]) or {},
                        log=lambda *_: None, prepare_invoices=prepare)
    assert prepared == [("台北", [320]), ("台中", [8])]
    # 台中發票排不進去 → 台中沒有其他步驟，整區略過
    assert created == [[{"region": "台北", "steps": {"allowance": [4], "invoice": [320]}, "sync_rows": []}]]


def test_queue_actions_without_invoice_queue_skips_invoice():
    created, logs = [], []
    batch.queue_actions([{"region": "台北", "row": 320, "actions": ["invoice"]}], False,
                        lambda action, params, created_by="": created.append(action) or {}, log=logs.append)
    assert created == [] and "開立發票未排入" in logs[0]


def test_run_plan_goes_region_by_region_in_order(monkeypatch):
    calls = []
    monkeypatch.setattr(batch, "sync_region", lambda region, log, rows: calls.append(("sync", region, sorted(rows)))
                        or {"done": sorted(rows), "failed": []})
    monkeypatch.setattr(batch, "record_to_calendar", lambda results, log=None: calls.append(("calendar",)))
    plan = [
        {"region": "台北", "steps": {"stored_value": [9], "credit_refund": [7], "invoice": [6], "allowance": [7]},
         "sync_rows": [6, 7, 9]},
        {"region": "桃園", "steps": {"atm_refund": [2], "allowance": [2]}, "sync_rows": [2]},
    ]
    code = batch.run_plan(plan, log=lambda *_: None,
                          run_step=lambda action, region, rows, cdp: calls.append((action, region)) or 0)
    assert code == 0
    # 鯨躍步驟（折讓單→發票）同一次登入，做完才登出一次，再做退款
    assert calls == [
        ("allowance", "台北"), ("invoice", "台北"), ("cetustek_logout", "台北"),
        ("stored_value", "台北"), ("credit_refund", "台北"),
        ("sync", "台北", [6, 7, 9]),
        ("allowance", "桃園"), ("cetustek_logout", "桃園"), ("atm_refund", "桃園"), ("sync", "桃園", [2]),
        ("calendar",),
    ]


def test_run_plan_keeps_cetustek_login_between_steps(monkeypatch):
    import os

    monkeypatch.setattr(batch, "sync_region", lambda region, log, rows: {"done": [], "failed": []})
    monkeypatch.setattr(batch, "record_to_calendar", lambda *a, **k: None)
    seen = []

    def run_step(action, region, rows, cdp):
        seen.append((action, os.environ.get("CETUSTEK_KEEP_LOGIN")))
        return 0

    plan = [{"region": "台北", "steps": {"allowance": [7], "invoice": [6]}, "sync_rows": []}]
    assert batch.run_plan(plan, log=lambda *_: None, run_step=run_step) == 0
    assert seen == [("allowance", "1"), ("invoice", "1"), ("cetustek_logout", None)]
    assert "CETUSTEK_KEEP_LOGIN" not in os.environ


def test_run_plan_failed_step_blocks_only_its_rows_and_still_syncs(monkeypatch):
    calls = []
    monkeypatch.setattr(batch, "sync_region", lambda region, log, rows: calls.append(("sync", region))
                        or {"done": [], "failed": []})
    monkeypatch.setattr(batch, "record_to_calendar", lambda *a, **k: None)
    plan = [
        {"region": "台北", "steps": {"allowance": [7], "credit_refund": [7], "stored_value": [9]}, "sync_rows": [7, 9]},
        {"region": "台中", "steps": {"stored_value": [3]}, "sync_rows": [3]},
    ]

    def run_step(action, region, rows, cdp):
        calls.append((action, region))
        return 1 if action == "allowance" else 0

    assert batch.run_plan(plan, log=lambda *_: None, run_step=run_step) == 1
    # 第 7 列折讓單失敗 → 第 7 列不退款；第 9 列扣儲值金照做
    assert calls == [("allowance", "台北"), ("cetustek_logout", "台北"), ("stored_value", "台北"),
                     ("sync", "台北"), ("stored_value", "台中"), ("sync", "台中")]


def test_run_plan_triplicate_failure_does_not_block_other_rows(monkeypatch):
    """2026-11-24：二聯改三聯第 377 列失敗，第 375 列退款、第 376／378 列扣儲值金照做。"""
    calls = []
    monkeypatch.setattr(batch, "sync_region", lambda region, log, rows: calls.append(("sync", sorted(rows)))
                        or {"done": [], "failed": []})
    monkeypatch.setattr(batch, "record_to_calendar", lambda *a, **k: None)
    monkeypatch.setattr(batch, "run_triplicates", lambda *a, **k: calls.append(("triplicate",)) or 1)
    plan = [{"region": "台北", "steps": {"triplicate": [377], "credit_refund": [375], "stored_value": [376, 378]},
             "triplicate_plans": {"377": {}}, "sync_rows": [375, 376, 377, 378]}]
    code = batch.run_plan(plan, log=lambda *_: None,
                          run_step=lambda action, region, rows, cdp: calls.append((action, rows)) or 0)
    assert code == 1
    assert calls == [("triplicate",), ("cetustek_logout", []), ("stored_value", [376, 378]),
                     ("credit_refund", [375]), ("sync", [375, 376, 377, 378])]


def test_vip_refund_coupon_flow():
    # ① 尚未歸零：歸零＋折讓單＋退款排在同一次執行（2026-11-25）
    item = plan(B="VIP待退券", X="AB1", Z="952", S="1000", R="信用卡")
    assert item["actions"] == ["stored_value", "allowance", "credit_refund"] and item["manual"] == []
    item = plan("台中", B="VIP待退券", X="AB1", Z="952", S="1000", T="985", R="ATM", P="012", Q="1")
    assert item["actions"] == ["stored_value", "allowance", "atm_refund"]
    # 折讓單缺資料（不能排入）→ 不退款
    item = plan(B="VIP待退券", M="2026/10/21", S="1000", R="信用卡")
    assert "credit_refund" not in item["actions"]
    # 已歸零但折讓單還沒開：開折讓單＋退款
    item = plan(B="VIP待退券", M="2026/10/21", X="AB1", Z="952", S="1000", R="信用卡")
    assert item["actions"] == ["allowance", "credit_refund"]
    # ② 已歸零（M）、折讓單完成：信用卡走藍新
    item = plan(B="VIP待退券", M="2026/10/21", AB="AL1", S="1000", R="信用卡")
    assert item["actions"] == ["credit_refund", "sync"] and item["manual"] == []
    # ③ 信用卡：各區都由 Agent 走藍新；ATM：台北／台中富邦，桃園／新竹／高雄由財務處理
    # （AE 已是目前狀態的回寫標記，只看退款分流）
    cells = dict(B="VIP待退券", M="2026/10/21", AB="AL1", S="1000", T="985", R="ATM", P="012", Q="1",
                 AE="更新系統（B欄：VIP待退券）")
    for region in batch.REGIONS:
        assert plan(region, **{**cells, "R": "信用卡"})["actions"] == ["credit_refund"]
    for region in ("台北", "台中"):
        assert plan(region, **cells)["actions"] == ["atm_refund"]
    for region in ("桃園", "新竹", "高雄"):
        item = plan(region, **cells)
        assert item["actions"] == [] and item["manual"] == [] and item["missing"] == []
        assert "退款由財務處理（完成後填 AC 退款時間）" in item["progress"]
    # ④ 退款完成 → 回寫，B 欄改為 VIP已退券
    item = plan(B="VIP待退券", M="2026/10/21", AB="AL1", AC="2026/10/22", S="1000", R="ATM")
    assert item["actions"] == ["sync"] and item["target_status"] == "VIP已退券"
    assert plan(R="信用卡", B="VIP已退券", S="1000", AC="2026/10/22")["actions"] == ["sync"]
    assert plan(R="信用卡", B="VIP已退券", AE="更新系統（B欄：VIP已退券）") is None


def test_formula_fixes_include_vip_refund_coupon():
    updates = batch.formula_fixes([["header"], row(B="VIP待退券", S="1000")])
    assert [u["range"] for u in updates] == ["Z2", "T2"]



def test_sync_region_logs_out_after_sync(monkeypatch):
    values = [["h"], row(R="信用卡", B="已退款", S="1000", AC="2026/10/22")]
    gets = []

    class WS:
        def get_all_values(self):
            return values

        def update_acell(self, cell, value):
            pass

    class Session:
        def get(self, url, timeout=None):
            gets.append(url)

    class CO:
        BASE_URL = "https://backend.example"

        @staticmethod
        def get_worksheet(region):
            return WS()

        @staticmethod
        def sync_one_to_purchase_edit(item, session=None, ui_logger=None):
            raise RuntimeError("找不到訂單")

        @staticmethod
        def mark_sheet_row_done(region, row_no, status, ui_logger=None):
            pass

    monkeypatch.setattr(batch, "_change_order", lambda: CO)
    monkeypatch.setattr(batch, "_login_session", lambda region, ui_logger=None: Session())
    result = batch.sync_region("台北", log=lambda *_: None)
    assert result["failed"] and gets == ["https://backend.example/logout"]  # 失敗也登出


def test_partial_progress_is_synced_once_with_current_status():
    # 新竹第 15 列：待收款、已開發票、客人未付款 → 先回寫，B 欄不變
    item = plan("新竹", R="信用卡", B="待收款", O="FP1", AA="2026/10/29")
    assert item["actions"] == ["sync"] and item["target_status"] == "待收款"
    # 已用目前狀態回寫過就不再列出；完成（已收款）時再回寫
    assert plan("新竹", R="信用卡", B="待收款", O="FP1", AA="2026/10/29", AE="更新系統（B欄：待收款）") is not None
    item = plan("新竹", R="信用卡", B="待收款", O="FP1", AA="2026/10/29", AD="2026-10-29 18:20:00", AE="更新系統（B欄：待收款）")
    # 已先回寫過：沒有要做的動作，但仍留在盤點清單並標示完成後要再回寫
    assert item["actions"] == [] and "已先回寫目前進度（2026-10-29 18:20:00），B 欄完成後需再回寫" in item["progress"]
    item = plan(R="信用卡", B="待收款", M="2026/10/30", N="1200", O="FP1", AA="2026/10/29", AE="更新系統（B欄：待收款）")
    assert item["actions"] == ["sync"] and item["target_status"] == "已收款"
    # 沒有任何進度的列不回寫；待扣儲值金回寫會改成完成狀態，不做部分回寫
    assert "sync" not in plan(B="待退款", X="AB1", Z="952", S="1000", R="信用卡")["actions"]
    assert "sync" not in plan(R="信用卡", B="待扣儲值金", N="500")["actions"]
    # 待退款已開折讓單、還在等退款：退款與回寫都排入
    assert plan(B="待退款", AB="AL1", S="1000", R="信用卡")["actions"] == ["credit_refund", "sync"]


def test_sync_region_writes_partial_rows_without_changing_status(monkeypatch):
    values = [["h"], row(B="待收款", O="FP1", AA="2026/10/29", R="ATM"), row(B="待退款", AB="AL1", S="10", R="ATM")]
    b_updates, marked = [], []

    class WS:
        def get_all_values(self):
            return values

        def update_acell(self, cell, value):
            b_updates.append((cell, value))

    class CO:
        @staticmethod
        def get_worksheet(region):
            return WS()

        @staticmethod
        def sync_one_to_purchase_edit(item, session=None, ui_logger=None):
            pass

        @staticmethod
        def mark_sheet_row_done(region, row_no, status, ui_logger=None):
            marked.append((row_no, status))

    monkeypatch.setattr(batch, "_change_order", lambda: CO)
    monkeypatch.setattr(batch, "_login_session", lambda region, ui_logger=None: "session")
    monkeypatch.setattr(batch, "_logout_session", lambda *a: None)
    assert batch.sync_region("新竹", log=lambda *_: None)["done"] == [2, 3]
    assert marked == [(2, "待收款"), (3, "待退款")] and b_updates == []


def test_merged_invoice_rows_go_to_invoice():
    """2026-11 Jenny：G 欄多張訂單（合併開立發票）→ 以第一張訂單資料開一張發票。"""
    multi = "LC00217202 LC00217177  LC00217199"
    item = plan(B="待處理發票", C="異動發票", G=multi)
    assert item["actions"] == ["invoice"] and item["amount"] == "3 張訂單"
    assert plan(B="待處理發票", C="合併開立發票", G=multi)["actions"] == ["invoice"]
    assert plan(B="待處理發票", C="合併開立發票")["missing"] == ["合併開立發票：G／J／K 欄要有兩張以上訂單編號"]
    # 寫了改三聯的仍走二聯改三聯
    tri = plan(B="待處理發票", C="異動發票", G=multi, K="改三聯\n12345678 檸檬清潔有限公司", X="AB12345678", Y="二聯式")
    assert tri["actions"] == ["triplicate"]


def test_backend_writeback_merged_and_replacement_invoice(monkeypatch):
    from tools.orders_system.memo_system import change_order as co

    assert co.split_order_numbers("LC00217202 LC00217177,LC00217202") == ["LC00217202", "LC00217177"]
    posted = []

    def fake_post(order_no, session, apply, ui_logger=None):
        form, controls = {"memoFinance": "舊備註"}, {"invoice_no": [{"type": "text", "context": "發票號碼"}],
                                                   "memoFinance": [{"type": "textarea", "context": "財務備註"}]}
        apply(form, controls, {"order_no": order_no})
        posted.append((order_no, form))

    monkeypatch.setattr(co, "_post_purchase_edit", fake_post)
    raw = row(B="已處理發票", C="合併開立發票", G="LC00217202 LC00217177", K="", O="AB11112222")
    co.sync_one_to_purchase_edit({"order_no": raw[6], "raw": raw, "status": "已處理發票"}, session=None)
    assert [o for o, _ in posted] == ["LC00217202", "LC00217177"]
    for _o, form in posted:
        assert form["invoice_no"] == "AB11112222"
        assert form["memoFinance"].startswith("合併開立發票AB11112222（LC00217202、LC00217177）")

    posted.clear()
    raw = row(B="已處理發票", C="二聯改三聯", G="LC00214828", K="原票CD1 改開 EF2", O="EF22223333")
    co.sync_one_to_purchase_edit({"order_no": raw[6], "raw": raw, "status": "已處理發票"}, session=None)
    assert posted[0][1]["invoice_no"] == "EF22223333"

    posted.clear()
    raw = row(B="已處理發票", C="車馬費發票", G="LC00217598", K="車馬費發票$200", O="GH33334444")
    co.sync_one_to_purchase_edit({"order_no": raw[6], "raw": raw, "status": "已處理發票"}, session=None)
    assert "invoice_no" not in posted[0][1]  # 車馬費是另一張發票，不改訂單主發票


def test_paid_but_uninvoiced_change_invoice_opens_invoice_first():
    """2026-11 Jenny：已收款但 O 還沒有發票的異動發票（含多張訂單合併）→ 先開立發票，不是直接回寫。"""
    multi = "LC00217202 LC00217177 LC00217199"
    item = plan(R="信用卡", B="已收款", C="異動發票", G=multi, N="14000")
    assert item["actions"] == ["invoice"] and item["amount"] == "14000"
    assert plan(R="信用卡", B="已收款", C="異動發票", G="LC00214828", N="500")["actions"] == ["invoice"]
    # 已經有發票 → 照舊回寫
    assert plan(R="信用卡", B="已收款", C="異動發票", G=multi, M="2026/10/17", N="14000", O="AB12345678",
                AA="2026/10/19")["actions"] == ["sync"]
    # 一般已收款（不是異動發票、單張訂單）照舊回寫；O 發票號碼空白就不回寫（2026-12-02）
    assert plan(R="信用卡", B="已收款", C="專員回報加時", G="LC00214828", M="2026/10/17", N="500",
                O="AB12345678", AA="2026/10/19")["actions"] == ["sync"]
    blocked = plan(R="信用卡", B="已收款", C="專員回報加時", G="LC00214828", M="2026/10/17", N="500")
    assert blocked["actions"] == [] and blocked["missing"] == ["回寫系統缺：O 發票號碼、AA 發票開立時間"]


def test_pending_invoice_candidates_merged_for_any_status(monkeypatch):
    from tools.invoice_center import pending_charge

    multi = "LC00217202 LC00217177"
    rows = [["待收款", "異動發票", "", "", "", multi, "韓耕柏", "", "", "", "", "", "", ""],
            ["已收款", "異動發票", "", "", "", multi, "韓耕柏", "", "", "", "", "", "", ""],
            ["待收款", "專員回報加時", "", "", "", "LC00214828", "陳", "", "", "", "", "", "", ""],
            ["已收款", "專員回報加時", "", "", "", "LC00214829", "陳", "", "", "", "", "", "", ""]]

    class WS:
        def get(self, _rng):
            return rows

    monkeypatch.setattr(pending_charge, "get_worksheet", lambda area: WS())
    got = {r["列號"]: r["_invoice_flow"] for r in pending_charge.get_pending_invoice_candidates("高雄")}
    assert got == {1: "merged", 2: "merged", 3: "charge"}


def test_merged_orders_listed_in_j_note():
    """2026-11-05 Jenny：G 只填一張、J 寫「服務訂單合併開立發票$14000 LC…；LC…」→ 合併開立，每張訂單都回寫發票號碼。"""
    from tools.orders_system.memo_system import change_order as co

    j = "服務訂單合併開立發票$14000  LC00217386 ; LC00217387 ; LC00217388 ; LC00217389"
    four = ["LC00217389", "LC00217386", "LC00217387", "LC00217388"]
    assert batch.row_orders(row(G="LC00217389", J=j)) == four
    # 已收款、還沒發票 → 先合併開立
    item = plan(R="信用卡", B="已收款", C="異動發票", G="LC00217389", J=j)
    assert item["actions"] == ["invoice"] and "合併開立" in item["progress"][0]
    # 之前只回寫 G 那一張（AE 是舊標記）→ 重新列出補回寫四張
    old = plan(R="信用卡", B="已收款", C="異動發票", G="LC00217389", J=j, M="2026/10/17", N="14000", O="AB12345678",
               AA="2026/10/19", AE="更新系統（B欄：已收款）")
    assert old["actions"] == ["sync"] and "補回寫 4 張" in old["progress"][0]
    assert plan(R="信用卡", B="已收款", C="異動發票", G="LC00217389", J=j, O="AB12345678",
                AE="更新系統（B欄：已收款）｜合併4張") is None
    # G 事後補齊訂單、AE 還是舊標記（當時只回寫一張）→ 也要重新回寫
    redo = plan(R="信用卡", B="已收款", C="異動發票", G="LC00217389\nLC00217386\nLC00217387\nLC00217388", J=j, O="AB1",
                M="2026/10/17", N="14000", AA="2026/10/19", AE="更新系統（B欄：已收款）")
    assert redo["actions"] == ["sync"] and "補回寫 4 張" in redo["progress"][0]
    # 不是合併開立：J 沒寫「合併」、G 只有一張 → 只有 G
    assert batch.row_orders(row(G="LC00217389", J="原訂單 LC00217386 改期")) == ["LC00217389"]
    # 合併開立（G 多張）→ G 原訂單＋J／K 所有訂單
    g = "LC00217389\nLC00217386\nLC00217387\nLC00217388 \nLC00217389"
    assert batch.row_orders(row(G=g, K="另有 LC00217400")) == four + ["LC00217400"]
    # 合併開立一定接回寫，不受「回寫系統」勾選影響
    item = plan(R="信用卡", B="待處理發票", C="異動發票", G=g, J=j)
    assert item["merged_orders"] == four and "回寫 4 張訂單發票號碼" in item["progress"][-1]
    assert batch.build_plan([dict(item, row=48)], do_sync=False)[0]["sync_rows"] == [48]

    posted = []

    def fake_post(order_no, session, apply, ui_logger=None):
        form, controls = {}, {"invoice_no": [{"type": "text", "context": "發票號碼"}],
                              "memoFinance": [{"type": "textarea", "context": "財務備註"}]}
        apply(form, controls, {"order_no": order_no})
        posted.append((order_no, form["invoice_no"]))

    import pytest
    mp = pytest.MonkeyPatch()
    mp.setattr(co, "_post_purchase_edit", fake_post)
    try:
        raw = row(R="信用卡", B="已收款", C="異動發票", G="LC00217389", J=j, O="AB12345678")
        co.sync_one_to_purchase_edit({"order_no": raw[6], "raw": raw, "status": "已收款"}, session=None)
    finally:
        mp.undo()
    assert posted == [(o, "AB12345678") for o in four]


def test_invoice_amount_correction_rows():
    # 2026-12 Jenny：改金額（修正發票金額）和三聯無關 → 不再自動折讓重開，停在鯨躍發票異動畫面人工處理
    k = "原發票開立折讓單，重新開立修正發票金額$9,000"
    item = plan(B="待處理發票", C="專員異動", K=k, X="AB12345678", S="8000")
    assert item["actions"] == ["invoice_info"] and not item["missing"] and not item["manual"]
    assert plan(B="待處理發票", C="專員異動", K=k, S="8000")["missing"] == ["缺原發票號碼（X），無法到鯨躍發票異動"]
    assert plan(B="待處理發票", C="車馬費發票", J="車馬費發票$200")["actions"] == ["invoice"]
    # 已開新發票（O）就只回寫
    assert plan(B="待處理發票", K=k, X="AB12345678", S="8000", O="CD12345678")["actions"] == ["sync"]


def test_queue_actions_prepares_correction_plans():
    items = [{"region": "台北", "row": 7, "actions": ["correction"]}]
    calls, tasks = [], []

    def prepare(region, rows, kind="triplicate"):
        calls.append((region, rows, kind))
        return {7: {"p": 7}}

    batch.queue_actions(items, False, lambda action, params, created_by: tasks.append(params) or {"task_id": "t"},
                        log=lambda _m: None, prepare_triplicates=prepare)
    assert calls == [("台北", [7], "correction")]
    entry = tasks[0]["plan"][0]
    assert entry["steps"] == {"correction": [7]} and entry["correction_plans"] == {"7": {"p": 7}}


# ---- 盤點自動補齊（自檸檬後台）／同步 ATM 工作表（2026-11-12）----

ORDER = {"purchase_id": "9", "order_no": "LC001", "customer_name": "王小明", "line_url": "https://chat.line.biz/x",
         "invoice_no": "AB12345678", "carrier_type": "二聯式", "payway": "ATM", "travel_fee": 300}


def test_backend_fill_refund_row_only_fills_blanks():
    fills = batch.backend_fill_values(row(B="待退款", H="手打姓名"), ORDER, {"refundAmount": "1,000"},
                                      customer_type="一般客", service_text="2026-11-20 (五) 09:00 - 12:00")
    assert fills == {"D": "https://chat.line.biz/x", "F": "一般客", "I": "2026-11-20 (五) 09:00 - 12:00",
                     "R": "ATM", "S": 1000, "X": "AB12345678", "Y": "二聯"}  # H 已有值不覆蓋；P／Q 不補


def test_backend_fill_skips_unknown_values():
    order = {**ORDER, "invoice_no": "儲值金", "payway": "非儲值金"}
    fills = batch.backend_fill_values(row(B="待退款", D="x", F="x", H="x", I="x"), order, {})
    assert fills == {}  # 發票號碼不標準、付款方式不確定、後台沒退款金額 → 都不猜
    vip = batch.backend_fill_values(row(B="VIP待退券", D="x", F="x", H="x", I="x", X="AB1", Y="二聯"),
                                    {**ORDER, "payway": "信用卡"}, {"refundAmount": "5000"})
    assert vip == {"R": "信用卡", "S": 5000}


def test_backend_fill_charge_row_needs_paid_flag_for_m():
    base = dict(B="待收款", D="x", F="x", H="x", I="x")
    unpaid = batch.backend_fill_values(row(**base), ORDER, {"isCharge": "1", "chargeDate": "2026-11-10",
                                                             "chargeAmount": "600", "chargePayment": "ATM"})
    assert unpaid == {"N": 600, "R": "ATM"}
    paid = batch.backend_fill_values(row(**base), ORDER, {"isCharge": "2", "chargeDate": "2026-11-10"})
    assert paid == {"M": "2026/11/10"}
    assert batch.backend_fill_values(row(B="待扣儲值金", D="x", F="x", H="x", I="x"), ORDER,
                                     {"chargeAmount": "800"}) == {"N": 800}
    fare = batch.backend_fill_values(row(B="待處理發票", C="車馬費發票", D="x", F="x", H="x", I="x"), ORDER, {})
    assert fare == {"J": "車馬費 $300", "X": "AB12345678", "Y": "二聯"}


def test_backend_fill_paid_refunded_invoice_from_backend():
    """2026-12 Jenny：不分 ATM／信用卡，後台已收款／已退款就補 M／AC，加收發票補 O／AA，折讓單號碼補 AB。"""
    base = dict(D="x", F="x", H="x", I="x", R="信用卡")
    charge = batch.backend_fill_values(row(B="待收款", N="800", **base), {**ORDER, "payway": "信用卡"},
                                       {"isCharge": "2", "chargeDate": "2026-12-04", "chargeInvoice": "hr60354613",
                                        "chargeInvoiceDate": "2026-12-04"})
    assert charge == {"M": "2026/12/04", "O": "HR60354613", "AA": "2026/12/04"}
    # 加收發票和原發票相同（不是新開的）不補
    assert batch.backend_fill_values(row(B="待收款", N="800", X="HR60354613", **base), ORDER,
                                     {"isCharge": "1", "chargeInvoice": "HR60354613"}) == {}
    refund = dict(B="待退款", S="1000", X="AB12345678", Y="二聯", **base)
    assert batch.backend_fill_values(row(**refund), ORDER, {"isRefund": "1", "refundDate": "2026-12-03"}) == {}
    done = batch.backend_fill_values(row(**refund), ORDER, {"isRefund": "3", "refundDate": "2026-12-03",
                                                            "refundNumber": "HR60355265"})
    assert done == {"AB": "HR60355265", "AC": "2026/12/03"}
    # 二聯改三聯：後台發票已換成新號碼 → 補 O；還是原號碼不補
    tri = dict(B="待處理發票", C="異動發票", X="AB12345678", Y="二聯", D="x", F="x", H="x", I="x")
    assert batch.backend_fill_values(row(**tri), {**ORDER, "invoice_no": "CD87654321"}, {}) == {"O": "CD87654321"}
    assert batch.backend_fill_values(row(**tri), ORDER, {}) == {}


def test_fill_due_only_pending_rows_after_cutoff():
    assert batch._fill_due(row(B="待退款"))
    assert not batch._fill_due(row(B="已退款"))
    assert not batch._fill_due(row(B="待退款", E="2026/10/15"))
    assert not batch._fill_due(row(B="待退款", G=""))


class FakeWs:
    def __init__(self):
        self.updates = []

    def batch_update(self, updates, value_input_option=None):
        self.updates.extend(updates)


class FakeChangeOrder:
    BASE_URL = "https://backend"

    @staticmethod
    def fetch_order_basic(order_no, session=None, by=None):
        return {**ORDER, "order_no": order_no}

    @staticmethod
    def _extract_purchase_state(soup):
        return {"refundAmount": "1000"}

    @staticmethod
    def _customer_type_from_order(order):
        return "一般客"

    @staticmethod
    def _format_service_datetime(service_date, period_text):
        return "2026-11-20 (五)"


def test_fill_from_backend_writes_blank_cells_and_logs_out(monkeypatch):
    class Session:
        def get(self, url, timeout=None):
            self.last = url
            return type("R", (), {"text": "", "raise_for_status": lambda self: None})()

    logged_out = []
    monkeypatch.setattr(batch, "_change_order", lambda: FakeChangeOrder)
    monkeypatch.setattr(batch, "_logout_session", lambda co, session, region, log: logged_out.append(region))
    values = [["header"], row(B="待退款", P="700", Q="123"), row(B="已退款", G="LC002")]
    ws = FakeWs()
    count = batch.fill_from_backend("台北", ws, values, log=lambda *_: None,
                                    session_factory=lambda region, ui_logger=None: Session())
    assert {u["range"] for u in ws.updates} == {"D2", "F2", "H2", "I2", "R2", "S2", "X2", "Y2", "AF2"} and count == 8
    assert "自檸檬後台補：" in batch._cell(values[1], "AF")  # 2026-12：AF 註記補了什麼
    assert logged_out == ["台北"] and batch._cell(values[1], "S") == "1000"


def test_fill_from_backend_login_failure_does_not_break_scan():
    def boom(region, ui_logger=None):
        raise RuntimeError("帳密未設定")
    logs = []
    assert batch.fill_from_backend("台北", FakeWs(), [["h"], row(B="待退款")], log=logs.append,
                                   session_factory=boom) == 0
    assert "登入檸檬後台失敗" in logs[0]


def test_atm_candidates_refund_negative_and_charge():
    values = [["h"],
              row(B="待退款", R="ATM", S="1000", H="王", I="2026-11-20 (五)", C="異動服務退款"),
              row(B="待收款", R="ATM", N="600", G="LC002", I="2026/12/01", C="異動服務收款", J="加購工具組"),
              row(B="待退款", R="信用卡", S="500", G="LC003"),          # 非 ATM
              row(B="待退款", R="ATM", S="500", G="LC004", AC="2026/11/11"),  # 已退款
              row(B="待收款", R="ATM", N="600", G="LC005", M="2026/11/11"),   # 已收款
              row(B="VIP待退券", R="ATM", S="500", G="LC006"),           # 只看待退款／待收款
              row(B="待退款", R="ATM", G="LC007")]                       # 沒金額
    rows = batch.atm_candidates(values)
    assert [(r["order_no"], r["amount"], r["kind"], r["year_month"]) for r in rows] == [
        ("LC001", -1000, "refund", "2026.11"), ("LC002", 600, "charge", "2026.12")]
    assert batch._atm_service_fee("refund", "") == ("清潔", "退款")
    assert batch._atm_service_fee("charge", rows[1]["change_text"]) == ("清潔", "工具組")
    assert batch._atm_service_fee("charge", "異動服務收款 加時") == ("清潔", "異動費")


def test_new_atm_rows_dedupes_by_order_and_amount():
    candidates = [{"order_no": "LC001", "amount": -1000}, {"order_no": "LC002", "amount": 600},
                  {"order_no": "LC003", "amount": 600}]
    atm_values = [[""] * 12 for _ in range(2)]
    atm_values[0][9], atm_values[0][11] = "LC001", "-1,000"   # 建立異動時已同步過
    atm_values[1][9], atm_values[1][11] = "LC002", "3200"     # 同訂單原付款，金額不同 → 仍要補
    assert [r["order_no"] for r in batch.new_atm_rows(candidates, atm_values)] == ["LC002", "LC003"]


def test_fill_from_backend_dry_run_does_not_write(monkeypatch):
    class Session:
        def get(self, url, timeout=None):
            return type("R", (), {"text": "", "raise_for_status": lambda self: None})()

    monkeypatch.setattr(batch, "_change_order", lambda: FakeChangeOrder)
    monkeypatch.setattr(batch, "_logout_session", lambda *a: None)
    ws, logs = FakeWs(), []
    count = batch.fill_from_backend("台北", ws, [["h"], row(B="待退款")], log=logs.append,
                                    session_factory=lambda region, ui_logger=None: Session(), dry_run=True)
    assert count == 8 and ws.updates == [] and "〔預覽〕" in logs[0] and "S=1000" in logs[0]


def test_fill_schedule_runs_daily_0750_before_atm_match():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from tools.scheduling import schedule_settings as ss

    tz = ZoneInfo("Asia/Taipei")
    rule = ss.parse_row(next(r for r in ss.DEFAULT_ROWS if r[1] == "change_order_fill"))
    assert rule.enabled and rule.errors == []
    due = lambda when: [r.key for r in ss.due([rule], when, lambda d: d.weekday() < 5)]
    assert due(datetime(2026, 11, 15, 7, 50, tzinfo=tz)) == ["change_order_fill"]  # 週日照跑
    assert due(datetime(2026, 11, 15, 8, 10, tzinfo=tz)) == []
    workflow, inputs = ss.dispatch_for(rule, datetime(2026, 11, 15, 7, 50, tzinfo=tz))
    assert workflow == "scheduled_change_order_check.yml" and inputs == {"target": "fill"}


def test_scheduled_fill_scans_without_reminders(monkeypatch):
    calls = []
    monkeypatch.setattr(batch, "scan", lambda regions, log: calls.append(regions) or [
        {"missing": ["缺退款銀行代碼／帳號（P／Q）"]}, {"missing": []}])
    monkeypatch.setattr(batch, "scan_report", lambda *a: (_ for _ in ()).throw(AssertionError("補齊排程不建提醒")))
    logs = []
    assert batch.scheduled_fill(["台北"], log=logs.append) == 0
    assert calls == [["台北"]] and any("仍未備妥 1 列" in line for line in logs)


def test_fill_and_sync_passes_dry_run_to_each_region(monkeypatch):
    calls = []
    monkeypatch.setattr(batch, "scan_region", lambda region, log, dry_run, **_: calls.append((region, dry_run)) or [
        {"region": region, "missing": []}])
    items = batch.fill_and_sync(["台北", "台中"], log=lambda *_: None, dry_run=True)
    assert calls == [("台北", True), ("台中", True)] and len(items) == 2


def test_kaohsiung_is_not_filled_from_backend():
    """2026-11-17 Jenny：高雄不用自檸檬後台補齊（不登入、不提醒）。"""
    def boom(*_a, **_k):
        raise AssertionError("不應登入")
    logs = []
    assert batch.fill_from_backend("高雄", object(), [["h"], ["x"] * 30], log=logs.append, session_factory=boom) == 0
    assert logs == []


def test_permission_error_message_is_readable():
    assert "沒有權限" in batch._error_text(PermissionError())
    assert batch._error_text(KeyError()) == "KeyError"
    assert batch._error_text(ValueError("壞了")) == "壞了"


def test_scheduled_fill_writes_execution_log(monkeypatch):
    calls = []
    monkeypatch.setattr(batch, "scan", lambda regions, log: [{"missing": []}, {"missing": ["x"]}])
    import tools.finance_management.execution_log as el
    monkeypatch.setattr(el, "log_execution", lambda **kw: calls.append(kw))
    logs = []
    assert batch.scheduled_fill(["台北"], log=logs.append) == 0
    assert calls == [{"tool": "清潔異動補齊＋同步ATM工作表", "area": "台北", "status": "成功",
                      "message": "盤點 2 列，仍未備妥 1 列"}]
    assert not [t for t in logs if "執行 Log 寫入失敗" in t]



def test_blank_payment_flow_r_blocks_sync():
    """2026-11-24：回寫系統加收／退款金流取 R 欄，R 空白就列為未備妥、不回寫（儲值金類不看 R）。"""
    done = plan(B="已退款", S="1000", AC="2026/10/22")
    assert done["actions"] == [] and done["missing"] == ["缺付款方式（R）：回寫系統退款金流不得空白"]
    ready = plan(B="待收款", M="2026/10/17", N="500", O="AB12345678", AA="2026/10/19")
    assert ready["actions"] == [] and "加收金流" in ready["missing"][0]
    partial = plan(B="待退款", S="10", AB="AL1")
    assert "sync" not in partial["actions"] and any("退款金流" in m or m == "缺付款方式（R）" for m in partial["missing"])
    assert plan(B="已扣儲值金", M="2026/10/17", N="500")["actions"] == ["sync"]
    assert plan(B="已退款", R="信用卡", S="1000", AC="2026/10/22")["actions"] == ["sync"]


def test_sync_requires_backend_fields_including_k():
    """2026-12-02 Jenny：回寫檸檬後台前，要同步的欄位都要有值（含 K 欄）；缺的列不回寫、列為未備妥。"""
    item = plan(R="信用卡", B="已退款", K="", S="1000", AC="2026/10/22")
    assert item["actions"] == [] and item["missing"] == ["回寫系統缺：K 備註"]
    item = plan(R="信用卡", B="已退款", X="AB12345678")  # 有原發票 → 也要折讓單號碼
    assert item["missing"] == ["回寫系統缺：S 退款金額、AB 折讓單號碼、AC 退款時間"]
    assert plan(R="信用卡", B="已退款", S="1000", AC="2026/10/22")["actions"] == ["sync"]  # 沒有原發票：不要求 AB
    assert plan(R="儲值金", B="已收款", M="2026/10/17", N="500")["actions"] == ["sync"]  # 儲值金付款：不要求發票
    assert plan(B="待返儲值金", S="500", AC="2026/10/22", K="")["missing"] == ["回寫系統缺：K 備註"]
    # 未完成先回寫：缺 K 只擋回寫，不擋折讓單／退款
    item = plan(B="待退款", K="", X="AB1", Z="952", S="1000", R="信用卡", AB="AL1")
    assert item["actions"] == ["credit_refund"] and "回寫系統缺：K 備註" in item["missing"]


def test_sync_region_reports_rows_blocked_by_missing_fields(monkeypatch):
    values = [["h"], row(R="信用卡", B="已退款", K="", S="1000", AC="2026/10/22")]
    logs = []

    class WS:
        def get_all_values(self):
            return values

    class CO:
        @staticmethod
        def get_worksheet(region):
            return WS()

    monkeypatch.setattr(batch, "_change_order", lambda: CO)
    monkeypatch.setattr(batch, "_login_session", lambda *a, **k: (_ for _ in ()).throw(AssertionError("不該登入")))
    result = batch.sync_region("台北", log=logs.append, rows={2})
    assert result == {"done": [], "failed": [(2, "回寫系統缺：K 備註")]}
    assert any("第 2 列不回寫" in line for line in logs)


def test_triplicate_keyword_only_needs_sanlian():
    """2026-11-24 Jenny：只要 C 或 K 有關鍵字「三聯」就排二聯改三聯。"""
    for k in ("開三聯 抬頭：田宅工程有限公司 統編：53699764", "需要三聯發票 統編：53699764 抬頭：田宅工程有限公司",
              "2026/11/24 LC00217726 異動發票--更改三聯 抬頭：田宅工程有限公司 統編：53699764"):
        item = plan(B="待處理發票", C="異動發票", K=k, X="FP56437015", Y="二聯")
        assert item["actions"] == ["triplicate"], (k, item)
    # 2026-12：沒有三聯的改統編 → 停在鯨躍發票異動畫面
    assert plan(B="待處理發票", C="異動發票", K="抬頭：田宅工程有限公司 統編：53699764",
                X="FP56437015", Y="二聯")["actions"] == ["invoice_info"]
    # K 提到三聯但 C 不是異動發票／二聯改三聯 → 人工確認
    assert plan(B="待處理發票", C="發票更正統編", K="改三聯 53699764 田宅工程有限公司", X="FP56437015")["manual"]


def test_remove_address_only_goes_to_cetustek_invoice_info():
    """2026-12 Jenny：異動發票--刪除發票地址（沒有三聯）→ 登入鯨躍查原發票，停在畫面人工變更發票資料。"""
    item = plan(B="待處理發票", C="異動發票", K="2026/12/01 LC00221324 異動發票--刪除發票地址",
                X="FP56437015", Y="二聯")
    assert item["actions"] == ["invoice_info"] and item["missing"] == [] and item["manual"] == []
    assert plan(B="待處理發票", C="異動發票", K="刪除發票地址", X="")["missing"] == [
        "缺原發票號碼（X），無法到鯨躍發票異動"]
    # 有三聯的照舊走二聯改三聯
    item = plan(B="待處理發票", C="異動發票", K="改三聯 53699764 田宅工程有限公司／地址刪除",
                X="FP56437015", Y="二聯")
    assert item["actions"] == ["triplicate"]


def _atm_row(when, order_no, amount, n="清潔", o="異動費"):
    r = [""] * 15
    r[0], r[1], r[2], r[4] = "2026/12/03", when, "CD轉收", str(abs(amount))
    r[8], r[9], r[10], r[11], r[13], r[14] = "2026.12", order_no, "黃妙禎", str(amount), n, o
    return r


def test_atm_paid_time_fills_m_and_ac():
    """2026-12 Jenny：ATM 工作表同訂單＋同金額＋清潔異動標示 → B 欄時間回填 M（待收款）／AC（待退款）。"""
    values = [[""] * len(LETTERS),
              row(B="待收款", G="LC00221209", N="800", E="2026/12/01"),
              row(B="待退款", G="LC00220592", S="2925", E="2026/12/02"),
              row(B="待收款", G="LC00221300", N="500", E="2026/12/02"),          # 金額不同
              row(B="待收款", G="LC00221400", N="600", E="2026/12/02", M="2026/12/01")]  # 已收款
    atm_values = [["header"],
                  _atm_row("2026/12/03 11:53:08", "LC00221209", 800),
                  _atm_row("2026/12/04 10:00:00", "LC00220592", -2925, o="退款"),
                  _atm_row("2026/12/04 10:00:00", "LC00221300", 900),
                  _atm_row("2026/12/04 10:00:00", "LC00221400", 600),
                  _atm_row("", "LC00221300", 500)]                                  # 還沒配對到入帳
    fills = batch.atm_paid_fills(values, atm_values)
    assert [(f["row"], f["letter"], f["value"]) for f in fills] == [
        (2, "M", "2026/12/03 11:53:08"), (3, "AC", "2026/12/04 10:00:00")]
    # 不是清潔異動標示的不算
    assert batch.atm_paid_fills(values[:2], [["h"], _atm_row("2026/12/03 11:53:08", "LC00221209", 800, o="")]) == []

    ws, logs = MagicMock(), []
    assert batch.fill_from_atm("台北", ws, values, logs.append, atm_values=atm_values) == 2
    assert ws.batch_update.call_args_list[0].args[0] == [
        {"range": "M2", "values": [["2026/12/03 11:53:08"]]}, {"range": "AC3", "values": [["2026/12/04 10:00:00"]]}]
    notes = ws.batch_update.call_args_list[1].args[0]  # 2026-12：AF 欄註記補了什麼
    assert [n["range"] for n in notes] == ["AF2", "AF3"]
    assert notes[0]["values"][0][0].endswith("自ATM 工作表補：M=2026/12/03 11:53:08")


def test_every_row_checks_k_note():
    """2026-12 Jenny：回寫會用到 K 欄，每一列都要確認 K 有資料。"""
    item = plan(B="待收款", K="", N="800", R="ATM")
    assert batch.MISSING_K in item["missing"]
    assert item["actions"] == ["invoice"]  # 開發票照常排，只是列未備妥
    # 已處理好要回寫的列只提醒一次（回寫系統缺：K 備註）
    done = plan(B="已退款", K="", R="信用卡", S="1000", AC="2026/10/22")
    assert sum("K" in m for m in done["missing"]) == 1
    assert batch.MISSING_K not in plan(B="待收款", N="800", R="ATM")["missing"]


def test_formula_fixes_fill_blank_k_only():
    """2026-12 Jenny：K 空白套公式，人工手 KEY 的維持；不處理狀態、無訂單、起算日前不補。"""
    values = [["header"], row(B="待收款", K=""), row(B="待收款", K="手打備註"),
              row(B="異動不處理", K=""), row(B="待收款", K="", G=""), row(B="待收款", K="", E="2026/10/15")]
    assert batch.formula_fixes(values) == [
        {"range": "K2", "values": [['=TEXT(E2,"YYYY/MM/DD")&" "&G2&" "&C2&"--"&J2']]}]


def test_fill_note_appends_af():
    """2026-12 Jenny：有補資料就在 AF 欄註記時間及內容，接在原本內容後面。"""
    from datetime import datetime
    values = [["header"], row(B="待收款"), row(B="待收款", AF="2026/12/01 09:00 自公式補：K 公式")]
    now = datetime(2026, 12, 5, 8, 30)
    updates = batch.fill_note_updates(values, {2: ["M=2026/12/04", "R=信用卡"], 3: ["O=HR60354613"]}, "檸檬後台", now)
    assert updates == [
        {"range": "AF2", "values": [["2026/12/05 08:30 自檸檬後台補：M=2026/12/04、R=信用卡"]]},
        {"range": "AF3", "values": [["2026/12/01 09:00 自公式補：K 公式\n2026/12/05 08:30 自檸檬後台補：O=HR60354613"]]}]


def test_non_sanlian_invoice_changes_stop_at_cetustek():
    """2026-12 Jenny：改發票、改統編、改金額，只要和三聯無關都預設停在鯨躍發票異動頁面。"""
    for c, k in (("發票資料變更", "買家Email改為 a@b.com"), ("發票更正統編", "統編改 12345678"),
                 ("發票折讓重開", "改金額$5000"), ("異動發票", "刪除發票地址"), ("發票載具變更", "改手機條碼")):
        item = plan(B="待處理發票", C=c, K=k, X="AB12345678")
        assert item["actions"] == ["invoice_info"], (c, item)
