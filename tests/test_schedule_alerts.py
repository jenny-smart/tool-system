"""排程異常提醒（tools/scheduling/alerts.py）：Mac 跳視窗、按已處理就不再跳、重跑成功自動算已處理。"""
import datetime as dt

from tools.scheduling import alerts
from tools.scheduling import calendar_record as cr

TZ = alerts.TZ
NOW = dt.datetime(2026, 12, 1, 1, 0, tzinfo=TZ)


class FakeSheet:
    """只實作 alerts 用到的 values().get／append／batchUpdate。"""

    def __init__(self):
        self.rows = []

    def spreadsheets(self):
        return self

    def values(self):
        return self

    def get(self, spreadsheetId, range):
        self._result = {"values": [list(r) for r in self.rows]}
        return self

    def append(self, spreadsheetId, range, valueInputOption, insertDataOption, body):
        self.rows.extend(list(r) for r in body["values"])
        self._result = {}
        return self

    def batchUpdate(self, spreadsheetId, body):
        for item in body["data"]:
            ref = item["range"].split("!")[1]
            col, row = ord(ref[0]) - ord("A"), int(ref[1:]) - 2
            while len(self.rows[row]) <= col:
                self.rows[row].append("")
            self.rows[row][col] = item["values"][0][0]
        self._result = {}
        return self

    def execute(self):
        return self._result


def _setup(monkeypatch):
    sheet, queued = FakeSheet(), []
    monkeypatch.setattr(alerts, "_ensure", lambda *a: None)
    monkeypatch.setattr(alerts, "_service", lambda service=None, spreadsheet_id="": (sheet, "id"))
    monkeypatch.setattr(alerts, "_queue", lambda alert_id, title, body, queue=None: queued.append(alert_id))
    monkeypatch.setattr(alerts, "_now", lambda: NOW)
    return sheet, queued


def _row(sheet, alert_id):
    return dict(zip(alerts.HEADERS, next(r for r in sheet.rows if r[0] == alert_id)))


def test_add_resolve_and_repop(monkeypatch):
    sheet, queued = _setup(monkeypatch)
    aid = alerts.add("vip_full_pipeline", "【排程異常】儲值金", "原因：429", now=NOW, log=lambda _t: None)
    assert aid == "20261201-vip_full_pipeline" and queued == [aid]
    # 同一天同一個功能再異常：更新內容，還在排隊就不再排
    alerts.add("vip_full_pipeline", "【排程異常】儲值金", "原因：429（第二次）", now=NOW, log=lambda _t: None)
    assert len(sheet.rows) == 1 and queued == [aid] and _row(sheet, aid)["內容"] == "原因：429（第二次）"
    # Mac 跳出：記最後跳出、清掉已排入
    assert alerts.is_open(aid)
    assert _row(sheet, aid)["已排入"] == ""
    # 不到 1 小時不再跳；超過 1 小時再排一次
    assert alerts.repop(now=NOW + dt.timedelta(minutes=30), log=lambda _t: None) == 0
    assert alerts.repop(now=NOW + dt.timedelta(minutes=61), log=lambda _t: None) == 1 and queued == [aid, aid]
    # 還在排隊（Mac 沒開）就不再堆
    assert alerts.repop(now=NOW + dt.timedelta(hours=3), log=lambda _t: None) == 0
    # 視窗按已處理 → 不再跳
    assert alerts.resolve(aid)
    assert _row(sheet, aid)["狀態"] == alerts.DONE and not alerts.is_open(aid)
    assert alerts.repop(now=NOW + dt.timedelta(hours=5), log=lambda _t: None) == 0


def test_rerun_success_resolves_open_alert(monkeypatch):
    sheet, queued = _setup(monkeypatch)
    aid = alerts.add("cash_gap", "【排程異常】現金缺口", "失敗", now=NOW, log=lambda _t: None)
    assert alerts.resolve_key("cash_gap") == 1
    assert _row(sheet, aid)["狀態"] == alerts.DONE and "重跑成功" in _row(sheet, aid)["處理時間"]


def test_calendar_record_raises_alert_and_resolves_on_success(monkeypatch):
    from unittest.mock import MagicMock

    from tools.scheduling import schedule_settings as ss

    monkeypatch.setenv("GITHUB_REPOSITORY", "jenny-smart/tool-system")
    monkeypatch.setenv("GH_TOKEN", "t")
    rules = [ss.parse_row([True, "notify", "寄送日排程結果通知", "07:00", "每日", "", "照跑", ss.MODE_DIRECT, "", ""]),
             ss.parse_row([True, "cash_gap", "現金缺口", "08:00", "每日", "", "照跑", ss.MODE_DIRECT, "", ""])]
    now = dt.datetime(2026, 11, 16, 9, 0, tzinfo=TZ)
    runs = [{"id": 1, "display_title": "cloud-20261116T0700-notify", "conclusion": "failure",
             "run_started_at": "2026-11-15T23:00:30Z", "updated_at": "2026-11-15T23:04:00Z"},
            {"id": 2, "display_title": "cloud-20261116T0800-cash_gap", "conclusion": "success",
             "run_started_at": "2026-11-16T00:00:30Z", "updated_at": "2026-11-16T00:04:00Z"}]

    def api(path, repo="", token=""):
        if "/jobs" in path:
            return {"jobs": [{"id": 5, "name": "run", "conclusion": "success", "steps": []}]}
        return {"workflow_runs": runs}

    class Alerts:
        OPEN = alerts.OPEN
        added, resolved = [], []

        def read_rows(self):
            return [{"功能代號": "cash_gap", "狀態": alerts.OPEN}]

        def resolve_key(self, key, rows=None):
            self.resolved.append(key)

        def add(self, key, title, body, log=print):
            self.added.append((key, title, body))

    fake = Alerts()
    service = MagicMock()
    service.events.return_value.list.return_value.execute.return_value = {"items": []}
    monkeypatch.setattr(cr, "completed_runs", lambda rules, since, api, log: [
        (rules[0], runs[0], "20261116T0700", ""), (rules[1], runs[1], "20261116T0800", "")])
    cr.record(now=now, rules=rules, api=api, service=service, calendar_id="x", log=lambda _t: None,
              fetch_log=lambda *a, **k: "2026-11-16T00:00:00Z ❌ 寄信失敗：SMTP\n", alerts_api=fake)
    assert fake.added and fake.added[0][0] == "notify" and fake.added[0][1] == "【排程異常】寄送日排程結果通知"
    assert "❌ 寄信失敗：SMTP" in fake.added[0][2]
    assert fake.resolved == ["cash_gap"]


def test_local_agent_task_failure_raises_alert_and_success_resolves(monkeypatch):
    """2026-12-04 Jenny：GitHub 只負責排入 Mac，Mac 任務失敗也要提醒；之後成功自動算已處理。"""
    from tools import local_agent

    calls = []
    monkeypatch.setattr(alerts, "add", lambda key, title, body, **kw: calls.append(("add", key, title, kw)))
    monkeypatch.setattr(alerts, "resolve_key", lambda key, **kw: calls.append(("resolve", key)))
    local_agent._agent_alert("recruit104.weekly_stats", "failed", "執行失敗（exit 2）｜❌ 104 登入頁沒有帶入電子信箱", {})
    local_agent._agent_alert("recruit104.weekly_stats", "completed", "執行完成", {})
    local_agent._agent_alert("notify.popup", "failed", "x", {})
    local_agent._agent_alert("fubon.download", "cancelled", "x", {"area": "台北"})
    assert calls[0][0] == "add" and calls[0][1] == "agent:recruit104.weekly_stats" and calls[0][3] == {"keep_existing": True}
    assert calls[1] == ("resolve", "agent:recruit104.weekly_stats") and len(calls) == 2
    calls.clear()  # 地區各自一筆：台中成功不會把台北的失敗算已處理
    local_agent._agent_alert("fubon.download", "failed", "x", {"area": "台北"})
    local_agent._agent_alert("fubon.download", "completed", "ok", {"area": "台中"})
    assert calls[0][1] == "agent:fubon.download:台北" and calls[1] == ("resolve", "agent:fubon.download:台中")
