"""月初排入拆兩段（2026-11-29 Jenny）：凌晨鯨躍＋藍新收退款／帳務，10:00 藍新發票＋現金缺口。"""
from datetime import date

from tools.finance_management import month_start_check as chk
from tools.scheduled_finance import runner


def _row(key, todo, runnable=True):
    return {"key": key, "todo": todo, "runnable": runnable}


def _run(monkeypatch, func, rows):
    created = []
    monkeypatch.setattr(chk, "collect_rows", lambda day, log=None: rows)
    monkeypatch.setattr(runner, "remind", lambda *a, **k: None)
    import tools.local_agent_queue as q

    monkeypatch.setattr(q, "create_task", lambda action, params, created_by="": created.append((action, params))
                        or {"task_id": "t"})
    assert func(date(2026, 12, 1)) == 0
    return created


def test_early_queues_cetustek_and_newebpay_files_balance_not_invoice(monkeypatch):
    rows = [_row("newebpay_files", ["台北", "高雄"]), _row("newebpay_balance", ["台北"]),
            _row("newebpay_invoice", ["台北"]), _row("paper", ["台北"]), _row("pdf", ["台中"]),
            _row("cash_gap", ["台北"])]
    created = _run(monkeypatch, runner.run_month_start_queue_early, rows)
    newebpay = [p for a, p in created if a == "newebpay.month_close"]
    assert {(tuple(p["areas"]), p["part"]) for p in newebpay} == {(("台北",), "download,balance"), (("新竹",), "download")}
    assert all("invoice" not in p["part"] for p in newebpay)
    batch = [p for a, p in created if a == "month_start.batch_run"]
    assert [p["steps"] for p in batch] == [["cetustek_download"], ["cash_gap"]] and batch[0]["period"] == "202611"
    assert created[-1][0] == "month_start.batch_run" and created[-1][1]["steps"] == ["cash_gap"]  # 現金缺口最後


def test_late_queues_invoice_then_cash_gap(monkeypatch):
    rows = [_row("newebpay_files", ["台北"]), _row("newebpay_invoice", ["桃園"]), _row("paper", ["台北"]),
            _row("cash_gap", [])]
    created = _run(monkeypatch, runner.run_month_start_queue, rows)
    assert created[0] == ("newebpay.month_close", {"period": "202611", "areas": ["桃園"], "part": "invoice",
                                                   "cdp_url": "http://127.0.0.1:9222"})
    assert created[1][0] == "month_start.batch_run" and created[1][1]["steps"] == ["cash_gap"]  # 發票後重算
    assert len(created) == 2  # 鯨躍、藍新收退款不在 09:00 排


def test_nothing_to_do_or_already_queued(monkeypatch):
    rows = [_row("newebpay_files", []), _row("paper", ["台北"], runnable=False), _row("newebpay_invoice", []),
            _row("cash_gap", [])]
    assert _run(monkeypatch, runner.run_month_start_queue_early, rows) == []
    assert _run(monkeypatch, runner.run_month_start_queue, rows) == []


def test_schedule_rows():
    from tools.scheduling.schedule_settings import DEFAULT_ROWS, FUNCTIONS

    keys = {r[1]: r for r in DEFAULT_ROWS}
    assert "month_start_queue_early" in FUNCTIONS and keys["month_start_queue_early"][3] == "05:00"
    assert keys["month_start_queue"][3] == "09:00"
