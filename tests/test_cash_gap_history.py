"""2026-12-03 Jenny：現金缺口按月份留紀錄，並記最後更新時間。"""
from unittest.mock import MagicMock

from tools.finance_management import cash_gap as cg


def test_history_rows_by_month():
    current = [["", "台北", "台中", "桃園", "新竹", "高雄", "ALL"],
               ["日期", "2026/11/30", "2026/11/30", "2026/11/30", "2026/11/30", "2026/11/30", "2026/11/30"],
               ["富邦餘額", 100, 200, 300, 400, 500, 1500],
               [],
               ["藍新帳務金額", 10, "", 30]]
    period, rows = cg.history_rows(current, "2026/12/03 10:00:00")
    assert period == "202611"
    assert rows[0] == ["202611", "日期", "2026/11/30", "2026/11/30", "2026/11/30", "2026/11/30", "2026/11/30",
                       "2026/11/30", "2026/12/03 10:00:00"]
    assert rows[1][:3] == ["202611", "富邦餘額", 100] and rows[2] == ["202611", "藍新帳務金額", 10, "", 30, "", "", "",
                                                                     "2026/12/03 10:00:00"]


def test_record_month_replaces_same_month_only():
    service = MagicMock()
    values = service.spreadsheets().values()
    current = [["", "台北", "台中", "桃園", "新竹", "高雄", "ALL"], ["日期"] + ["2026/11/30"] * 6, ["富邦餘額", 1, 2, 3, 4, 5, 15]]
    old = [["202611", "富邦餘額", 9], ["202610", "富邦餘額", 8]]
    values.get.return_value.execute.side_effect = [{"values": current}, {"values": old}]
    service.spreadsheets().get.return_value.execute.return_value = {"sheets": [{"properties": {"title": cg.HISTORY_SHEET_NAME}}]}
    assert cg.record_month(service, "id", log=lambda _m: None) == "202611"
    written = values.update.call_args_list[-1].kwargs["body"]["values"]
    assert written[0] == cg.HISTORY_HEADER
    assert [r[:3] for r in written[1:]] == [["202611", "日期", "2026/11/30"], ["202611", "富邦餘額", 1], ["202610", "富邦餘額", 8]]
    stamp = values.update.call_args_list[0].kwargs
    assert stamp["range"].endswith("I1:I2") and stamp["body"]["values"][0] == ["最後更新"]
