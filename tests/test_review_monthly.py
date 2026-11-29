"""年度review 每月整理：欄位顯示規則、清掉舊分組、現金缺口區塊寫入位置與內容。"""
from datetime import date

from tools.finance_management import review_monthly as rm

# 台北財報 row1（A 標題、B 起每月實際／預估、Z/AA 年度合計）
HEADER = ["台北服務"] + [f"2026.{m:02d}{k}" for m in range(1, 13) for k in ("實際", "預估")] + ["2026實際", "2026預估", "#REF!"]
# 台北財報目前疊在一起的分組（T～Z 一組會連 10 月預估一起收起）
GROUPS = [{"depth": 1, "range": {"startIndex": s, "endIndex": e}} for s, e in
          [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 16), (19, 26)]] + \
         [{"depth": 2, "range": {"startIndex": 20, "endIndex": 25}}]


def test_hidden_columns_only_forecast_up_to_period():
    """2026-11-04 Jenny：期別（含）以前只看預估；期別之後全收；年度實際合計 Z 收起、年度預估合計 AA 顯示。"""
    cols = rm.classify_header(HEADER)
    hidden = rm.hidden_columns(cols, (2026, 10), last_index=rm.letter_index("Z"))
    letters = {rm.column_letter(i) for i in hidden}
    actual = {rm.column_letter(1 + 2 * (m - 1)) for m in range(1, 13)}  # B, D, …, X
    assert actual <= letters  # 每月實際都收起
    assert {"W", "Y", "Z"} <= letters  # 11、12 月預估、2026實際
    assert not ({"C", "E", "S", "U", "AA"} & letters)  # 1～10 月預估、2026預估 顯示
    assert len(hidden) == 12 + 2 + 1


def test_hidden_columns_stop_at_last_index():
    cols = rm.classify_header(HEADER)
    hidden = rm.hidden_columns(cols, (2026, 10), last_index=rm.letter_index("Y"))
    assert "Z" not in {rm.column_letter(i) for i in hidden}


def test_layout_requests_clear_deepest_first_then_regroup():
    cols = rm.classify_header(HEADER)
    clear, regroup, hidden = rm.layout_requests(9, cols, GROUPS, (2026, 10), rm.letter_index("Z"))
    deletes = [r["deleteDimensionGroup"]["range"] for r in clear if "deleteDimensionGroup" in r]
    assert len(deletes) == len(GROUPS) and (deletes[0]["startIndex"], deletes[0]["endIndex"]) == (20, 25)
    assert clear[-1]["updateDimensionProperties"]["properties"] == {"hiddenByUser": False}
    added = [(r["addDimensionGroup"]["range"]["startIndex"], r["addDimensionGroup"]["range"]["endIndex"])
             for r in regroup if "addDimensionGroup" in r]
    assert (21, 26) in added  # 11 月實際～2026實際（V～Z）連續收成一組
    assert all(not (s <= 20 < e) for s, e in added)  # 10 月預估（U）不在任何分組
    assert hidden == 15


def test_groups_outside_month_span_are_kept():
    cols = rm.classify_header(HEADER)
    clear, _regroup, _ = rm.layout_requests(9, cols, [{"depth": 1, "range": {"startIndex": 30, "endIndex": 35}}], (2026, 10))
    assert not any("deleteDimensionGroup" in r for r in clear)


def test_cash_gap_block_position_and_values():
    assert rm.column_letter(rm.block_start(1)) == "I" and rm.column_letter(rm.block_start(10)) == "CC"
    assert rm.column_letter(rm.block_start(9)) == "BU"
    cash = rm.cash_gap_values([
        ["", "台北", "台中", "桃園", "新竹", "高雄", "ALL"], ["日期", "2026/10/31"],
        ["富邦餘額", 100, 10, 1, 2, "錯誤：「財報」"], ["元大餘額", 5, 1, 0, 0, 3],
        ["行銷費用(廣告)", 10, 1, 1, 1, 0], ["行銷費用(服務)", 1, 0, 0, 0, 0],
        ["專員承攬費", 7, 0, 0, 0, 0], ["藍新發票金額", 41654, 4384, 10841, 1624, 1624],
    ])
    existing = [["", "台北", "台中", "桃園", "新竹", "高雄", "ALL"]] + [[]] * 18 + [["現金總金額", "=CD14-SUM(CD15:CD19)"]]
    data, skipped = rm.build_block_updates("現金缺口", date(2026, 10, 31), [["a"] * 7] * 8, cash, existing, "2026/10")
    cells = {d["range"].split("!")[1]: d["values"][0][0] for d in data}
    assert cells["CD14"] == 105 and "CH14" not in cells and "高雄 現金餘額" in skipped
    assert cells["CD23"] == 11 and cells["CD22"] == 7 and cells["CD38"] == 41654  # 藍新發票金額→38
    assert "CD26" not in cells and "CD40" not in cells and not any("藍新帳務" in x for x in skipped)
    assert cells["CC33"] == "2026/10-現金缺口"
    assert "CD20" not in cells and cells["CE20"] == "=CE14-SUM(CE15:CE19)"  # 已有公式不覆蓋
    assert any(d["range"].endswith("CC2:CI2") for d in data) and any(d["range"].endswith("CC3:CI10") for d in data)


def test_cash_gap_block_newebpay_balance_rows():
    cash = rm.cash_gap_values([
        ["", "台北", "台中", "桃園", "新竹", "高雄", "ALL"], ["日期", "2026/10/31"],
        ["藍新帳務日期", "2026-11-01 13:01:59", "", "2026-11-01 09:00:00"], ["藍新帳務金額", 461580, "", 1200],
    ])
    data, _ = rm.build_block_updates("現金缺口", date(2026, 10, 31), [], cash, [], "2026/10")
    cells = {d["range"].split("!")[1]: d["values"][0][0] for d in data}
    assert cells["CD39"] == "2026-11-01 13:01:59" and cells["CD40"] == "461580" and cells["CF40"] == "1200"
    assert cells["CC39"] == "藍新帳務日期" and cells["CC40"] == "藍新帳務金額" and cells["CC38"] == "藍新發票金額"


def test_review_two_percent_label_and_clear_related_fee():
    cash = rm.cash_gap_values([
        ["", "台北", "台中", "桃園", "新竹", "高雄", "ALL"], ["日期", "2026/10/31"],
        [0.02, 5, 0, 0, 0, 0], ["藍新帳務日期", "", "2026-11-01 13:01:56"], ["藍新帳務金額", "", "179340"],
    ])
    data, skipped = rm.build_block_updates("現金缺口", date(2026, 10, 31), [], cash, [], "2026/10")
    cells = {d["range"].split("!")[1]: d["values"] for d in data}
    assert cells["CD24"] == [[5]] and not any("2%" in s for s in skipped)  # 2% 那格是 0.02
    assert cells["CD26:CH26"] == [[""] * 5]  # 相關費用空白
    assert "CD40" not in cells and cells["CE40"] == [["179340"]]  # 台北還沒查不寫 0


def test_review_keeps_balance_formula():
    raw = [["", "台北", "台中", "桃園", "新竹", "高雄", "ALL"], ["日期", "2026/11/30"],
           ["藍新帳務日期", "2026-12-01 01:05:00"], ["藍新帳務金額", 505484]]
    formulas = [r[:] for r in raw]
    formulas[3] = ["藍新帳務金額", "=421184+84300"]
    cash = rm.cash_gap_values(raw)
    rm.keep_formulas(cash, rm.cash_gap_values(formulas))
    data, _ = rm.build_block_updates("現金缺口", date(2026, 11, 30), [], cash, [], "2026/11")
    cells = {d["range"].split("!")[1]: d["values"][0][0] for d in data}
    assert cells[f"{rm.column_letter(rm.block_start(11) + 1)}40"] == "=421184+84300"
