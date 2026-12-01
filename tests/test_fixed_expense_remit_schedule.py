from datetime import date

from tools.finance_management import fixed_expense_transfer, taichung_fixed_expense
from tools.scheduled_finance import runner
from tools import local_agent_queue


def test_schedule_writes_fixed_entries_and_only_reminds_remit(monkeypatch):
    """2026-12-02 Jenny：10 日 10:00 排程不排富邦匯款（要在 Tools App 勾選），高雄及學院直接寫台北財報分錄。"""
    from tools.finance_management import month_start_check as chk

    def rows(todo):
        return [chk.make_row("fixed_remit", "各區固定費用", {a: (chk.FAIL, f"{a} 待匯款") for a in todo},
                             "fixed_remit", required=tuple(todo))]
    calls = iter([rows(["台中", "高雄"]), rows(["台中"])])
    monkeypatch.setattr(chk, "collect_mid_rows", lambda day, log=None: next(calls))
    entries = []
    monkeypatch.setattr(chk, "run_fixed_amount_entries",
                        lambda row, period, messages, runner=None: entries.append((period, row["todo"])))
    monkeypatch.setattr(taichung_fixed_expense, "taichung_status", lambda period: {"applicable": False, "missing": []})
    monkeypatch.setattr(local_agent_queue, "create_task", lambda *a, **k: (_ for _ in ()).throw(AssertionError("不該排入")))
    reminders = []
    monkeypatch.setattr(runner, "remind", lambda title, body, prefix: reminders.append(body))
    assert runner.run_fixed_expense_remit(date(2026, 11, 10)) == 0
    assert entries == [("202610", ["台中", "高雄"])]
    assert "台中 待匯款" in reminders[0] and "勾選「富邦匯款」" in reminders[0]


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
    queued = []
    monkeypatch.setattr(local_agent_queue, "create_task", lambda *a, **k: queued.append(a) or {"task_id": "T"})
    monkeypatch.setattr(runner, "remind", lambda title, body, prefix: None)
    runner.run_fixed_expense_remit(date(2026, 12, 10))
    assert queued == []

