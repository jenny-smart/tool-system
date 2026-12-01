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
    assert {(tuple(p["areas"]), p["part"]) for p in newebpay} == {(("台北",), "all"), (("新竹",), "download")}  # 台北一次登入做三項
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
    assert "month_start_queue_early" in FUNCTIONS and keys["month_start_queue_early"][3] == "07:00"
    assert keys["month_start_queue"][3] == "09:00"


def test_revenue_reconcile_waits_for_newebpay_and_cetustek(monkeypatch):
    from tools.finance_management import revenue_batch

    def row(key, todo, ok=()):
        return {"key": key, "todo": todo, "runnable": True,
                "cells": {a: (chk.OK if a in ok else chk.FAIL, "") for a in chk.AREAS}}
    rows = [row("revenue_cash_flow", ["台北", "台中", "桃園"], ok=["新竹"]),
            row("newebpay_files", ["台中"], ok=["台北", "桃園", "新竹", "高雄"]),
            row("paper", ["桃園"], ok=["台北", "台中", "新竹", "高雄"]),
            row("fubon", [], ok=["台北", "台中", "桃園", "新竹", "高雄"])]
    monkeypatch.setattr(chk, "collect_rows", lambda day, log=None: rows)
    monkeypatch.setattr(runner, "_now", lambda: runner.datetime(2026, 12, 1, 9, 0, tzinfo=runner.TW_TZ))
    ran = []
    monkeypatch.setattr(revenue_batch, "run", lambda period, areas, steps, log=None: ran.append((period, areas)) or [])
    assert runner.run_revenue_reconcile(date(2026, 12, 1)) == 0
    assert ran == [("202611-2", ["台北"])]  # 台中缺藍新、桃園缺鯨躍；新竹已完成不重跑
    # 台北富邦明細還沒到月底（月底 ATM 沒進來）→ 等
    rows[-1] = row("fubon", ["台北"], ok=["台中", "桃園", "新竹", "高雄"])
    ran.clear()
    assert runner.run_revenue_reconcile(date(2026, 12, 1)) == 0 and ran == []
    # 09:00 前（08:10 ATM 對帳前）一律不跑
    rows[-1] = row("fubon", [], ok=chk.AREAS)
    monkeypatch.setattr(runner, "_now", lambda: runner.datetime(2026, 12, 1, 7, 30, tzinfo=runner.TW_TZ))
    assert runner.run_revenue_reconcile(date(2026, 12, 1)) == 0 and ran == []


def test_runner_installs_google_retry(monkeypatch):
    import services.google_api_retry as retry

    calls = []
    monkeypatch.setattr(retry, "install_gspread_retry", lambda: calls.append("gspread"))
    monkeypatch.setattr(retry, "install_googleapiclient_retry", lambda: calls.append("api"))
    monkeypatch.setattr(runner, "run_cash_gap", lambda today: 0)
    assert runner.main(["cash_gap", "--date", "2026-12-01"]) == 0
    assert calls == ["gspread", "api"]


def test_failed_job_prints_result_summary_without_calendar_reminder(monkeypatch, capsys):
    """2026-12-01 Jenny：失敗不另建提醒行事曆；印 📋 結果行給【排程】紀錄與【每日統整】用。"""
    import pytest
    import services.google_api_retry as retry

    monkeypatch.setattr(retry, "install_gspread_retry", lambda: None)
    monkeypatch.setattr(retry, "install_googleapiclient_retry", lambda: None)
    reminders = []
    monkeypatch.setattr(runner, "remind", lambda *a, **k: reminders.append(a))

    def boom(today):
        runner.log("❌ 公式套用失敗：APIError 429")
        raise RuntimeError("429 Quota exceeded")
    monkeypatch.setattr(runner, "run_vip_full_pipeline", boom)
    with pytest.raises(RuntimeError):
        runner.main(["vip_full_pipeline", "--date", "2026-12-01"])
    out = capsys.readouterr().out
    assert "📋 原因：Google 每分鐘讀寫上限（429）" in out and "📋 失敗：公式套用失敗" in out
    assert reminders == []


def test_calendar_record_uses_result_summary_lines():
    from tools.scheduling.calendar_record import result_lines

    log = "\n".join(["2026-12-01T00:41:00.0000000Z ⚠️ 手機 0900000001 查詢超過 3 頁，略過",
                     "2026-12-01T00:48:00.0000000Z 台北儲值金結算 AS 欄公式完成：2024 筆",
                     "2026-12-01T00:48:01.0000000Z 📋 原因：Google 每分鐘讀寫上限（429），已改成自動等一下重試；請補跑一次",
                     "2026-12-01T00:48:01.0000000Z 📋 失敗：公式套用失敗"])
    assert result_lines(log) == ["原因：Google 每分鐘讀寫上限（429），已改成自動等一下重試；請補跑一次", "失敗：公式套用失敗"]


def test_summarize_failure_names_missing_package_and_exception():
    tb = "Traceback (most recent call last):\nModuleNotFoundError: No module named 'modules'\n\n" \
         "Traceback (most recent call last):\nModuleNotFoundError: No module named 'pytz'\n"
    assert runner.summarize_failure([tb])[0] == "原因：雲端少裝 Python 套件 pytz（要加進 requirements.txt）"
    assert runner.summarize_failure(["Traceback\nKeyError: '台北'\n"])[0] == "原因：KeyError：'台北'"
