"""2026-12-03 Jenny：已經標好的列（可能手動調過，例如電費分兩個月）規則要改先問，確認後才改並在 R 欄記原本的值。"""
from unittest.mock import MagicMock

from tools.finance_management import statement_rules as sr


def _rule():
    return sr.Rule([True, "電費", "D", "包含", "電費", "", "", "", "水電費", 0, "電費", False,
                    "更新原列", "", "", "", ""])


def _run(confirm):
    header = [""] * 18
    manual = ["", "", "", "台電電費", 3000, "", "", "", "水電費", "", "2026/11/05", "2026.10-電費（分兩月）"]
    blank = ["", "", "", "台電電費", 2000, "", "", "", "", "", "2026/11/06", "2026.11-"]
    service = MagicMock()
    result = sr._apply_rules_to_values([header, manual, blank], [_rule()], "id", "富邦更新", None, None,
                                       False, confirm, service)
    data = service.spreadsheets().values().batchUpdate.call_args.kwargs["body"]["data"]
    return result, {d["range"]: d["values"][0][0] for d in data}


def test_labeled_row_needs_confirmation():
    result, writes = _run(confirm=False)
    assert result["confirm_rows"] == 1 and "第2列 L 2026.10-電費（分兩月）→2026.11-電費" in result["confirm_detail"]
    assert "'富邦更新'!L2" not in writes and writes["'富邦更新'!L3"] == "2026.11-電費"  # 沒標的照改


def test_confirmed_overwrite_records_previous_value():
    result, writes = _run(confirm=True)
    assert result["confirm_rows"] == 0 and writes["'富邦更新'!L2"] == "2026.11-電費"
    assert "覆蓋前 I=水電費、L=2026.10-電費（分兩月），已確認" in writes["'富邦更新'!R2"]
