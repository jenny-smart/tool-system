"""2026-12-04 Jenny：內勤薪資管理改名薪資系統，分【內勤】【承攬專員】；即時試算派送 salary-system。"""
import toolapp


def test_salary_system_groups_and_names():
    names = toolapp.SYSTEM_FUNCTIONS_BY_TYPE["staff_payroll"]
    display, headers = toolapp._grouped_select_options(names)
    assert headers == {"── 內勤 ──", "── 承攬專員 ──"}
    assert display[0] == "── 內勤 ──" and display[-2] == "── 承攬專員 ──"
    assert toolapp.staff_payroll_function("【內勤】內勤結算") == "內勤結算"
    assert toolapp.get_system_type_label("staff_payroll") == "薪資系統"


def test_dispatch_live_estimate(monkeypatch):
    import requests

    sent = {}

    class Resp:
        status_code, text = 204, ""

    monkeypatch.setattr(toolapp, "get_secret_text", lambda k, d="": "tok" if k == "SALARY_SYSTEM_DISPATCH_TOKEN" else "")
    monkeypatch.setattr(requests, "post", lambda url, headers, json, timeout: sent.update(url=url, json=json) or Resp())
    msg = toolapp.dispatch_live_estimate(["台北"], "2026-12-04")
    assert sent["url"].endswith("/jenny-smart/salary-system/actions/workflows/live-estimate.yml/dispatches")
    assert sent["json"] == {"ref": "main", "inputs": {"region": "台北", "date": "2026-12-04"}} and "已啟動即時試算" in msg
