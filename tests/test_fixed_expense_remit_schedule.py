from datetime import date

from tools.finance_management import fixed_expense_transfer, taichung_fixed_expense
from tools.scheduled_finance import runner
from tools.scheduling import schedule_settings
from tools import local_agent_queue


def test_schedule_skips_kaohsiung(monkeypatch):
    status = [
        {"area": "台中", "total": 10000, "memo": "", "fixed": False, "self_remit": False, "done": False, "detail": "待匯款"},
        {"area": "高雄", "total": 40000, "memo": "", "fixed": True, "self_remit": False, "done": False, "detail": "待匯款"},
    ]
    periods = []
    monkeypatch.setattr(fixed_expense_transfer, "remit_status", lambda period: periods.append(period) or status)
    monkeypatch.setattr(taichung_fixed_expense, "taichung_status", lambda period: {"applicable": False, "missing": []})
    monkeypatch.setattr(schedule_settings, "get_mode", lambda key, default: schedule_settings.MODE_QUEUE)
    queued, months = [], []
    monkeypatch.setattr(local_agent_queue, "create_task",
                        lambda action, params, created_by="": queued.append(params["area"]) or months.append(params["month"]) or {"task_id": "T"})
    reminders = []
    monkeypatch.setattr(runner, "remind", lambda title, body, prefix: reminders.append(body))
    assert runner.run_fixed_expense_remit(date(2026, 11, 10)) == 0
    assert queued == ["台中"]
    assert periods == ["202611"] and months == ["202611"]  # 2026-12-02：匯執行月份（記帳月份）那欄
    assert "高雄" not in reminders[0]


def test_agent_command_allow_posted():
    from tools import local_agent

    base = {"area": "台中", "month": "202611", "selected_rows": [41, 47]}
    assert "--allow-posted" not in local_agent.build_fubon_fixed_expense_transfer(base)
    assert "--allow-posted" in local_agent.build_fubon_fixed_expense_transfer(dict(base, allow_posted=True))


def test_remit_status_remitted_but_entries_missing(monkeypatch):
    """2026-12-01 Jenny：第74列已匯但財報分錄沒寫完 → 不算完成，只補分錄不再匯款。"""
    plan = {"area": "桃園", "report_area": "桃園", "total": 88366, "memo": "", "transfer_mark": "桃園:7/31",
            "taipei_rows": [["a"], ["b"]], "area_rows": [["c"]], "period": "202606"}
    monkeypatch.setattr(fixed_expense_transfer, "preview_fixed_expenses",
                        lambda period, area: {"plans": [plan], "skipped_areas": []})
    monkeypatch.setattr(fixed_expense_transfer, "missing_entry_count", lambda p: 3)
    row = fixed_expense_transfer.remit_status("202606")[0]
    assert not row["done"] and row["entries_only"] and "待寫分錄 3 列" in row["detail"]
    monkeypatch.setattr(fixed_expense_transfer, "missing_entry_count", lambda p: 0)
    row = fixed_expense_transfer.remit_status("202606")[0]
    assert row["done"] and not row["entries_only"]
    plan["transfer_mark"] = ""
    monkeypatch.setattr(fixed_expense_transfer, "missing_entry_count", lambda p: 3)
    row = fixed_expense_transfer.remit_status("202606")[0]
    assert not row["done"] and not row["entries_only"] and row["detail"] == "待匯款"


def test_schedule_does_not_bank_entries_only(monkeypatch):
    status = [{"area": "桃園", "total": 88366, "memo": "", "fixed": False, "self_remit": False,
               "entries_only": True, "done": False, "detail": "已匯，待寫分錄"}]
    monkeypatch.setattr(fixed_expense_transfer, "remit_status", lambda period: status)
    monkeypatch.setattr(taichung_fixed_expense, "taichung_status", lambda period: {"applicable": False, "missing": []})
    monkeypatch.setattr(schedule_settings, "get_mode", lambda key, default: schedule_settings.MODE_QUEUE)
    queued = []
    monkeypatch.setattr(local_agent_queue, "create_task", lambda *a, **k: queued.append(a) or {"task_id": "T"})
    monkeypatch.setattr(runner, "remind", lambda title, body, prefix: None)
    runner.run_fixed_expense_remit(date(2026, 12, 10))
    assert queued == []


def test_fixed_expense_month_is_execution_month_except_first_day():
    from tools.common.execution_month import fixed_expense_month

    assert fixed_expense_month(date(2026, 12, 10)) == "202612"
    assert fixed_expense_month(date(2026, 12, 1)) == "202611"  # 每月 1 日執行前一月
    assert fixed_expense_month(date(2027, 1, 1)) == "202612"
