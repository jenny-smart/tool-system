from tools.annual_rollover.payroll_rollover import (
    access_formula, Cell, latest_month_only, PAYROLL_FILES, Grid, bump_year_title, carry_formula, december_roster, grant_formula, leave_names,
    plan_summary, read_layout, retarget_importrange, set_anchor, shift_refs,
)

# 欄位：A 月份標題、B 索引、C 編號、D 姓名、E 原底薪、F 津貼加給、G 加班（SUMIFS）、
#       H 特休、I 特休結餘、J 2025特休（結轉）、K 2026特休（當年度）、L 剩餘特休
HEADERS = ["", "月份", "員工編號", "姓名", "原底薪", "津貼加給", "加班", "特休", "特休結餘",
           "2025特休", "2026特休", ""]


def f(text):
    return Cell(formula=text)


def v(value, effective=None):
    return Cell(value=value, effective=value if effective is None else effective)


def person_row(row, anchor, code, name, base, leave_row):
    return [
        f(f'=A$3&".{"01" if anchor == 4 else "12"}"') if row == anchor else f(f"=A{row - 1}"),
        f(f"=A${anchor}&D{row}"), v(code), Cell(formula=f"=VLOOKUP($C{row},'員工個資'!$A:$M,2,FALSE)", effective=name),
        Cell(formula=f"=E{row - 2}" if anchor == 6 else "", value=None if anchor == 6 else base, effective=base),
        v(10000),
        f(f"=SUMIFS('假單統計'!$G:$G,'假單統計'!$B:$B,$D{row},'假單統計'!$A:$A,$A$4,'假單統計'!$F:$F,G$1)"),
        f(f"=SUMIF('假單統計'!C:G,B{row},'假單統計'!G:G)"),
        f(f"=VLOOKUP(D{row},D4:I5,6,FALSE)-H{row}+K{row}"),
        f(f"='假單統計'!AA{leave_row}"),
        f(f"=IFNA(VLOOKUP(B{row},'假單統計'!AH:AK,4,FALSE),0)"),
        f(f"='假單統計'!AC${leave_row}"),
    ]


def sample_grid():
    rows = {1: [v(h) for h in HEADERS], 2: [], 3: [v(2026)]}
    rows[4] = person_row(4, 4, "T1", "甲", 30000, 2)
    rows[5] = person_row(5, 4, "T9", "離職者", 28000, 3)
    rows[6] = person_row(6, 6, "T1", "甲", 32000, 2)
    rows[7] = person_row(7, 6, "T2", "乙", 40000, 4)
    rows[8] = [v(""), v(1), v(2), v(3)]                      # 索引列
    rows[9] = [v(2025), f("=A$9&D9"), v("T1"), v("甲"), v(32000)]   # 年度區塊（數字年度）
    rows[10] = [v(""), f("=A$9&D10"), v("T9"), v("離職者"), f("=E5")]
    rows[11] = [f('=A3&"年終"'), f("=A$9&D11"), v("T1"), v("甲"), v(32000)]  # 另一區塊，錨點指到第 9 列
    return Grid(rows)


def test_shift_refs_skips_other_sheets_and_strings():
    out, bad = shift_refs("=SUM(G5:L5)+'假單統計'!AA5+VLOOKUP(\"G5\",X$2:Y5,2)+$A$4", lambda r: r + 10)
    assert out == "=SUM(G15:L15)+'假單統計'!AA5+VLOOKUP(\"G5\",X$2:Y15,2)+$A$4"
    assert bad == []
    out, bad = shift_refs("=G122", lambda r: None)
    assert out == "=G122" and bad == [122]
    assert shift_refs("=A$61&D68", lambda r: r - 7, absolute=True)[0] == "=A$54&D61"
    assert shift_refs("=LOG10(A5)", lambda r: 9)[0] == "=LOG10(A9)"


def test_set_anchor_only_month_criteria():
    assert set_anchor("=SUMIFS(X:X,'假單統計'!$A:$A,$A$4)", 40) == "=SUMIFS(X:X,'假單統計'!$A:$A,$A$40)"
    assert set_anchor("=$A$4+1", 40) == "=$A$4+1"


def test_layout_and_roster():
    layout = read_layout(sample_grid(), 2026)
    assert [(r.row, r.month, r.code) for r in layout.month_rows] == [(4, 1, "T1"), (5, 1, "T9"), (6, 12, "T1"), (7, 12, "T2")]
    assert layout.lower_start == 8
    roster, skipped = december_roster(layout)
    assert [r.code for r in roster] == ["T1", "T2"] and skipped == []


def test_plan_months_follow_december_roster():
    plan = plan_summary(sample_grid(), 2026)
    assert plan.warnings == []
    assert plan.month_end == 3 + 12 * 2 == 27
    jan_t1, jan_t2, feb_t1, dec_t2 = plan.values[4], plan.values[5], plan.values[6], plan.values[27]
    assert jan_t1[0] == '=A$3&".01"' and jan_t2[0] == "=A4" and feb_t1[0] == '=A$3&".02"'
    assert jan_t2[1] == "=A$4&D5" and dec_t2[1] == "=A$26&D27"
    assert jan_t1[4] == 32000.0 and jan_t2[4] == 40000.0          # 1 月底薪＝前一年度 12 月
    assert feb_t1[4] == "=E4"                                     # 之後＝上個月同一人
    assert jan_t1[5] == "" and dec_t2[5].startswith("=ROUND($E27/240*")  # 津貼清空、12 月放特休結算
    assert "$A$26" in dec_t2[6] and "$D27" in dec_t2[6]            # 月份錨點指到 12 月第一列
    assert jan_t1[7] == "=SUMIF('假單統計'!C:G,B4,'假單統計'!G:G)"
    assert jan_t1[9].startswith("=IFERROR(INDEX('假單統計'!$AA:$AA,MATCH($D4")   # 結轉用姓名對
    assert feb_t1[9] == ""
    assert jan_t1[8] == "=J4-H4+K4" and feb_t1[8] == "=I4-H6+K6"
    assert "COUNTIF('假單統計'!$AX:$AX,B4),24,0)" in jan_t1[10]
    assert jan_t1[11].startswith("=IFERROR(INDEX('假單統計'!$AC:$AC,MATCH($D4")
    assert plan.headers == {9: "2026特休", 10: "2027特休"}


def test_plan_lower_blocks_use_roster():
    plan = plan_summary(sample_grid(), 2026)
    rows = [plan.values[r] for r in range(28, plan.lower_end + 1)]
    assert rows[0][1:4] == [1, 2, 3]                                # 索引列照留
    block = rows[1:3]
    assert block[0][0] == 2026 and block[0][1] == "=A$29&D29"      # 數字年度＋1
    assert [b[2] for b in block] == ["T1", "T2"]                    # 離職者換成 12 月名單
    assert block[0][4] == "=E26" and block[1][4] == "=E27"          # 底薪＝本人 12 月
    second = rows[3:5]
    assert second[0][0] == '=A3&"年終"' and second[0][1] == "=A$29&D31"   # 錨點跟著搬
    assert plan.lower_end == 32


def test_leave_names_and_formulas():
    roster, _ = december_roster(read_layout(sample_grid(), 2026))
    assert leave_names(roster, "台北") == ["甲", "乙"]
    roster[0].name = "賴彥妃"
    assert leave_names(roster, "台北") == ["乙"]
    assert carry_formula("OLD", 3) == '=N(IFERROR(VLOOKUP($L3,IMPORTRANGE("OLD","假單統計!L:AV"),37,FALSE),0))'
    g = grant_formula(2)
    assert "AK2" in g and "+8" not in g and "VALUE($AH$1)" in g


def test_mirror_and_titles():
    old = "13A3CDIbTBvZuUSiwXdbOq_flxiURx72GeW_tLxKMibg"
    assert retarget_importrange(f'=importrange("{old}","員工個資!a1:m")', "NEWID" * 8, 2026, 2027) == \
        f'=importrange("{"NEWID" * 8}","員工個資!a1:m")'
    assert retarget_importrange("=importrange('2025勞健保勞退'!A1,\"2026薪資總表!a1:bh\")", "X" * 40, 2026, 2027) == \
        "=importrange('2025勞健保勞退'!A1,\"2027薪資總表!a1:bh\")"
    assert bump_year_title("2026薪資總表") == "2027薪資總表"
    assert bump_year_title("2025勞健保勞退") == "2026勞健保勞退"
    assert bump_year_title("假單統計") == "假單統計"


def test_access_prompt_cell_not_wrapped():
    f = access_formula("OLD")
    assert f.startswith('=IF(ISERROR(IMPORTRANGE("OLD","假單統計!AV1")),IMPORTRANGE(') and "已連線" in f


def test_roster_keeps_latest_month_and_file_list():
    assert latest_month_only(["mail", "202610", "202612", "202611", "說明"]) == ["202610", "202611"]
    names = [p for _, _, p, _ in PAYROLL_FILES]
    assert "{y}元大帳戶-台北" in names and "{y}元大帳戶-桃園" in names and "{y}內勤薪資名冊" in names
