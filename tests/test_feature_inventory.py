from tools.annual_rollover import feature_inventory as fi
from tools.common import year_roots

HEADER = [[""], [""], ["類別", "地區", "根目錄ID", "根目錄名稱", "年度資料夾", "子資料夾", "檔名",
                       "適用起年", "使用系統", "備註", "模式", "結果"]]


def _roots(rows):
    return year_roots.YearRoots(HEADER + rows, drive_factory=lambda: object(), writer=None)


def _fake_resolve(missing=()):
    def resolve(drive, rule, year, area="", file_index=0):
        if (rule.category, area) in missing:
            raise FileNotFoundError(f"找不到「{year}{rule.category}-{area}」")
        return f"id-{rule.category}-{area}-{file_index}", f"{year}/{rule.category}-{area}"
    return resolve


def test_root_dep_ok_and_missing(monkeypatch):
    monkeypatch.setattr(year_roots, "resolve", _fake_resolve(missing={("服務異動", "新竹")}))
    roots = _roots([
        ["內勤工作表單", "台北／台中／高雄", "R1", "", "{YYYY}", "", "{YYYY}{地區}內勤工作表單", "", "", "", "根目錄"],
        ["服務異動", "桃園／新竹", "R2", "", "{YYYY}", "", "{YYYY}服務異動-{地區}", "", "", "", "比對"],
    ])
    feature = fi.Feature("order-system", "清潔異動", [fi.Dep("root", "內勤工作表單", ["台北"]),
                                                       fi.Dep("root", "服務異動", ["桃園", "新竹"])])
    rows = fi.Checker(roots, 2027).run([feature])
    status = {(r["地區"], r["檢查項目"]): r["結果"] for r in rows}
    assert status[("台北", "內勤工作表單")] == fi.OK
    assert status[("桃園", "服務異動")] == fi.OK          # root 找法不看 K 欄模式
    assert status[("新竹", "服務異動")] == fi.TODO


def test_choose_dep_not_switched_is_todo_with_reason(monkeypatch):
    monkeypatch.setattr(year_roots, "resolve", _fake_resolve())
    roots = _roots([["財報", "台北", "R", "", "{YYYY}年", "", "台北{YYYY}財報", "", "", "", "比對"]])
    checker = fi.Checker(roots, 2027)
    checker.switch_notes = {"4": "L 欄比對有不一致"}
    rows = checker.run([fi.Feature("tool-system", "財報設定", [fi.Dep("choose", "財報")])])
    assert [r["結果"] for r in rows] == [fi.TODO]
    assert "未自動切換：L 欄比對有不一致" in rows[0]["新年度檔／說明"]


def test_missing_category_row_is_todo():
    roots = _roots([])
    rows = fi.Checker(roots, 2027).run([fi.Feature("x", "f", [fi.Dep("root", "大掃除", ["共用"])])])
    assert rows[0]["結果"] == fi.TODO and "沒有「大掃除／共用」" in rows[0]["新年度檔／說明"]


def test_generate_param_calendar_and_manual():
    checker = fi.Checker(
        None, 2027,
        generate_rows=[{"功能": "財務報表", "狀態": "已執行", "說明": "最後執行 x"},
                       {"功能": "內勤表單", "狀態": "只預覽", "說明": "最後預覽 y"}],
        param_rows=[{"項目": "財務管理｜年度review｜年度彙總列代號", "目前值": "2026"}],
        calendar_days=365,
    )
    checker.before_new_year = True
    rows = checker.run([
        fi.Feature("t", "a", [fi.Dep("generate", "財務報表"), fi.Dep("generate", "內勤表單")]),
        fi.Feature("t", "b", [fi.Dep("param", "財務管理｜年度review｜年度彙總列代號")]),
        fi.Feature("t", "c", [fi.Dep("calendar")]),
        fi.Feature("t", "大掃除 {Y}", [fi.Dep("manual", "「{P}大掃除」改名「{Y}大掃除」")]),
    ])
    assert [r["結果"] for r in rows] == [fi.OK, fi.TODO, fi.PENDING, fi.OK, fi.MANUAL]
    assert rows[-1]["功能"] == "大掃除 2027"
    assert rows[-1]["檢查項目"] == "「2026大掃除」改名「2027大掃除」"


def test_config_lookup_errors_become_todo():
    def lookup(key, area):
        if area == "台中":
            raise FileNotFoundError("找不到 2027 年度檔案")
        return "nid", "2027專員名冊與時數-台北"
    rows = fi.Checker(None, 2027, config_lookup=lookup).run(
        [fi.Feature("t", "名冊", [fi.Dep("config", "roster", ["台北", "台中"])])])
    assert [r["結果"] for r in rows] == [fi.OK, fi.TODO]


def test_summarize_id_table():
    values = [["", "", "", "", "", "", "", "", "", "", "2026"], [],
              ["功能", "2026 檔名（自動）", "2026 ID（自動）", "2026 GID（自動）",
               "2027 檔名（自動）", "2027 ID（自動）"],
              ["a", "2026台北財報", "old1", "0", "2027台北財報", "new1"],
              ["b", "2026名冊", "old2", "0", "", ""],
              ["c", "", "", "", "", ""]]
    info = fi.summarize_id_table(values, "2026", 2027)
    assert info["has_year_columns"] == "TRUE"
    assert info["missing_ids"] == "2026名冊"
    checker = fi.Checker(None, 2027, id_table_lookup=lambda s: info)
    checker.before_new_year = True
    rows = checker.run([fi.Feature("salary-system", "ID總表", [fi.Dep("id_table", "salary-system")])])
    assert [r["結果"] for r in rows] == [fi.OK, fi.TODO, fi.TODO]   # 缺 ID：K1 不能切


def test_merge_existing_keeps_confirm_and_note_and_sorts():
    rows = [
        {"系統": "s", "功能": "f1", "地區": "台北", "檢查項目": "i", "找法": "", "結果": fi.OK,
         "新年度檔／說明": "", "處理方式": ""},
        {"系統": "s", "功能": "f2", "地區": "台北", "檢查項目": "i", "找法": "", "結果": fi.TODO,
         "新年度檔／說明": "", "處理方式": ""},
    ]
    existing = [fi.HEADERS, ["s", "f1", "台北", "i", "", "需處理", "", "", "TRUE", "已看過", "old"]]
    table = fi.merge_existing(rows, existing, "now")
    assert table[0] == fi.HEADERS
    assert table[1][1] == "f2" and table[1][fi.CONFIRM_COL] is False
    assert table[2][1] == "f1" and table[2][fi.CONFIRM_COL] is True and table[2][fi.NOTE_COL] == "已看過"


def test_registry_covers_three_systems():
    systems = {f.system for f in fi.FEATURES}
    assert {"tool-system", "salary-system", "order-system"} <= systems
    kinds = {d.kind for f in fi.FEATURES for d in f.deps}
    assert kinds <= set(fi.HOW)


def test_all_area_rule_expands_to_each_region(monkeypatch):
    monkeypatch.setattr(year_roots, "resolve", _fake_resolve(missing={("財報", "高雄")}))
    roots = _roots([["財報", "各地區", "R", "", "{YYYY}年", "", "{地區}{YYYY}財報", "", "", "", "根目錄"]])
    rows = fi.Checker(roots, 2027).run([fi.Feature("tool-system", "明細", [fi.Dep("root", "財報")])])
    assert [r["地區"] for r in rows] == fi.ALL5
    assert {r["地區"]: r["結果"] for r in rows}["高雄"] == fi.TODO


class _Sheets:
    """run() 用到的最小 Sheets 模擬：記錄寫入。"""

    def __init__(self, tables, id_tables):
        self.tables, self.id_tables, self.writes = tables, id_tables, []

    def spreadsheets(self):
        return self

    def values(self):
        return self

    def get(self, spreadsheetId, range=None, fields=None):
        if range is None:
            return _R({"sheets": []})
        return _R({"values": self.tables.get(range.split("'")[1], [])})

    def batchGet(self, spreadsheetId, ranges):
        k1, values = self.id_tables[spreadsheetId]
        return _R({"valueRanges": [{"values": [[k1]]}, {"values": values}]})

    def batchUpdate(self, spreadsheetId, body):
        self.writes.extend(body.get("data", []))
        return _R({})

    def update(self, spreadsheetId, range, valueInputOption, body):
        self.writes.append({"id": spreadsheetId, "range": range, "values": body["values"]})
        return _R({})


class _R:
    def __init__(self, v):
        self.v = v

    def execute(self):
        return self.v


ID_VALUES = [[], [], ["功能", "2026 檔名", "2026 ID", "2026 GID", "2027 檔名", "2027 ID"],
             ["a", "2026x", "o", "0", "2027x", "n"]]


def _run_switch(monkeypatch, today_year):
    monkeypatch.setattr(year_roots, "resolve", _fake_resolve())
    roots = _roots([["財報", "台北", "R", "", "{YYYY}年", "", "台北{YYYY}財報", "", "", "", "比對"]])
    sheets = _Sheets(
        {"參數設定": [["h"], ["財務管理", "年度review", "共用", "年度彙總列代號", "2026", "TRUE"]]},
        {sid: ("2026", ID_VALUES) for sid in fi.ID_TABLES.values()})
    msg, rows = fi.run(sheets, "m", roots, 2027, [], write=False, today_year=today_year)
    return sheets, roots, rows


def test_run_switches_roots_anytime_but_params_and_k1_only_from_new_year(monkeypatch):
    sheets, roots, rows = _run_switch(monkeypatch, today_year=2026)
    assert roots.rules[0].mode == year_roots.MODE_ROOT
    assert any(w.get("range") == "'年度根目錄設定'!K4" for w in sheets.writes)
    assert not any("參數設定" in w.get("range", "") or w.get("range", "").endswith("K1") for w in sheets.writes)
    assert rows[0]["功能"] == "自動切換紀錄"
    k1 = [r for r in rows if r["檢查項目"] == "K1 參照年度"]
    assert {r["結果"] for r in k1} == {fi.PENDING}

    sheets, roots, rows = _run_switch(monkeypatch, today_year=2027)
    assert any(w.get("range") == "'參數設定'!E2" for w in sheets.writes)
    assert sum(1 for w in sheets.writes if w.get("range", "").endswith("!K1")) == len(fi.ID_TABLES)
    k1 = [r for r in rows if r["檢查項目"] == "K1 參照年度"]
    assert {r["結果"] for r in k1} == {fi.OK}
    assert all("已自動切換 2026 → 2027" in r["新年度檔／說明"] for r in k1)


def test_default_year():
    from datetime import datetime
    assert fi.default_year(datetime(2027, 1, 1)) == 2027
    assert fi.default_year(datetime(2026, 12, 2)) == 2027
