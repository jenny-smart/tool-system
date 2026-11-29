from datetime import date

import pytest

from tools.finance_management import cash_gap_salary as cs

AR = cs.column_index("AR")


def _row(period, name, amount):
    r = [""] * (AR + 2)
    r[0], r[3], r[AR] = period, f" {name}", amount
    return r


CONFIG = {
    "column": "AR",
    "fallback_period": "2026.12",
    "areas": {"台北": ["蔡燕萍", "楊淑慧"], "台中": []},
}

VALUES_2026 = [
    ["", "月份", "員工編號", "姓名"],
    _row("2026.11", "蔡燕萍", " 149,376 "),
    _row("2026.11", "楊淑慧", " 61,824 "),
    _row("2026.11", "曾寶彤", " 50,000 "),  # 不在名單
    _row("2026.12", "蔡燕萍", "100"),
    _row("2026.12", "楊淑慧", "  - "),
]


def test_column_index():
    assert cs.column_index("A") == 0
    assert cs.column_index("AR") == 43


def test_sums_only_listed_names_for_period():
    total = cs.configured_staff_salary("台北", date(2026, 11, 30), CONFIG, reader=lambda area, year: VALUES_2026)
    assert total == 149376 + 61824


def test_empty_list_is_zero_and_unlisted_area_is_none():
    reader = lambda area, year: pytest.fail("不該讀薪資總表")
    assert cs.configured_staff_salary("台中", date(2026, 11, 30), CONFIG, reader=reader) == 0
    assert cs.configured_staff_salary("高雄", date(2026, 11, 30), CONFIG, reader=reader) is None


def test_2027_without_data_falls_back_to_2026_12():
    asked = []

    def reader(area, year):
        asked.append(year)
        if year == 2027:
            raise FileNotFoundError("2027台北薪資單總表")
        return VALUES_2026

    assert cs.configured_staff_salary("台北", date(2027, 3, 31), CONFIG, reader=reader) == 100
    assert asked == [2027, 2026]


def test_no_rows_at_all_raises():
    with pytest.raises(ValueError):
        cs.configured_staff_salary("台北", date(2026, 5, 31), {**CONFIG, "fallback_period": ""},
                                   reader=lambda area, year: VALUES_2026)


def test_repo_config_lists():
    config = cs.load_salary_config()
    assert config["column"] == "AR"
    assert config["areas"]["台北"] == ["蔡燕萍", "楊淑慧", "蕭鵬翔", "張齊恩"]
    assert config["areas"]["桃園"] == ["黃信強", "梁怡潔", "沈宛茹", "葉頎允"]
    assert config["areas"]["台中"] == [] and config["areas"]["新竹"] == []
