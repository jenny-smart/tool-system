"""每日統整（tools/scheduling/daily_digest.py）：用 11/27～11/28 排程記錄的實際內容測解析與輸出。"""
import datetime as dt

from tools.scheduling import daily_digest as dd

TZ = dd.TZ
DAY = dt.date(2026, 11, 28)


def ev(eid, title, hhmm, desc, day=DAY):
    h, m = (int(x) for x in hhmm.split(":"))
    start = dt.datetime.combine(day, dt.time(h, m), TZ)
    return {"id": eid, "summary": title, "description": desc,
            "start": {"dateTime": start.isoformat()}, "end": {"dateTime": start.isoformat()}}


PERF_08 = ("執行結果：\n✅ 登入成功：***\n"
           "✅ 本月（2026/11）業績（截至 11/28 08:10）：台北 3,200,000／台中 289,800／桃園 1,015,036／新竹 174,330／高雄 199,750；合計 4,878,916\n"
           "✅ 次月（2026/12）業績（截至 11/28 08:10）：台北 2,700,000／台中 271,200／桃園 1,070,174／新竹 141,970／高雄 168,600；合計 4,351,944\n"
           "\n✅　op_performance_report（op-system）\n排程時段：2026-11-28 08:10\nGitHub：https://github.com/x/y/actions/runs/1")
PERF_18 = ("執行結果：\n"
           "✅ 當日訂購（2026-11-28，截至 18:03）已付款：台北 20,600／台中 0／桃園 8,100／新竹 0／高雄 0；合計 28,700（另儲值金 0）\n"
           "✅ 當日訂購（2026-11-28，截至 18:03）待付款：台北 2,050／台中 0／桃園 0／新竹 0／高雄 0；合計 2,050（另儲值金 0）\n"
           "✅ 本月（2026/11）業績（截至 11/28 18:03）：台北 3,215,200／台中 289,800／桃園 1,015,036／新竹 174,330／高雄 199,750；合計 4,894,116\n"
           "✅ 次月（2026/12）業績（截至 11/28 18:03）：台北 2,739,900／台中 271,200／桃園 1,070,174／新竹 141,970／高雄 168,600；合計 4,391,844\n"
           "\n✅　op_performance_report（op-system）\n排程時段：2026-11-28 18:10\nGitHub：https://github.com/x/y/actions/runs/2")

EVENTS = [
    ev("a1", "【排程】日排程 ✅", "01:02",
       "執行結果：\n⚠️ 一鍵日排程 secrets TOML 注入失敗：No module named 'toml'\n"
       "⚠️ 一鍵日排程 secrets env 注入失敗：No secrets found.\n✅ 本次日排程全部執行成功\n\n"
       "✅　schedule_report（tool-system）\n排程時段：2026-11-28 01:00\nGitHub：https://github.com/x/y/actions/runs/3"),
    ev("a2", "【排程】【投資】資產快照 ✅", "08:03", "執行結果：\n已寫入\n\n✅　invest_snapshot（investment-system）"),
    ev("a3", "【排程】【OP】業績報表更新（op-system app） ✅", "08:12", PERF_08),
    ev("a4", "【排程】新訓退訓實境費用（台北／台中） ❌ 失敗", "06:01",
       "執行結果：\n✅ 台北：退款金額 H 欄更新 0 列\n❌ 台中 新訓退訓實境費用失敗：HttpError 400 Unable to parse range: '基本資料、協議規章'!A:G\n"
       "❌ Process completed with exit code 1.\n\n❌ 失敗　field_trainee_fee（tool-system）\n排程時段：2026-11-28 06:00\n"
       "GitHub：https://github.com/x/y/actions/runs/4"),
    ev("a5", "【排程】客服排程 ❌ 失敗", "02:35",
       "執行結果：\n[ERROR] Step 1 失敗：APIError: [-1]\n❌ 執行失敗：service_schedule_stats（exit 1）\n"
       "❌ Google Sheets APIError [-1]\n\n❌ 失敗　service_all（tool-system）\n排程時段：2026-11-28 02:30\n"
       "GitHub：https://github.com/x/y/actions/runs/5"),
    ev("a6", "清潔異動未備妥：2 筆", "11:00",
       "2026/11/28 清潔異動未備妥 2 筆\n\n・[高雄] 待扣儲值金 LC00220718（官紀暄）缺儲值金金額（N）（第57列）\n"
       "・[高雄] 待返儲值金 LC00208332（洪可欣）缺儲值金金額（S）（第58列）\n\n補齊資料後，可到 Tools App 處理。"),
    ev("a7", "【評價客訴】台北 1 筆、台中 0 筆（11/28）", "08:01",
       "區間：11/27 07:00 ～ 11/28 07:00（評價時間）\n\n■ 台北：新增 1 筆\nhttps://docs.google.com/x\n"
       "2026-11-27 20:21 楊靜蘭 LC00219808：服務滿意度尚可／尚可\n\n■ 台中：新增 0 筆\nhttps://docs.google.com/y"),
    ev("a8", "【客人備註】台北 1 筆、台中 0 筆；客服備註 2 筆（異動 1）（11/28）", "08:31",
       "區間：x\n\n■ 台北：貼入 1 筆\nhttps://docs.google.com/x\nLC00221442 吳佳蓁 2026/12/17：華固得月\n"
       "□ 客服備註①②③：貼入 2 筆\nhttps://docs.google.com/z\n（無異動 1 筆請看工作表）\n"
       "③ LC00221432 黃志忠：保留原備註＋註記　⚠️ 項目／N→O\n\n■ 台中：貼入 0 筆"),
    ev("a9", "【未配班剩1人】台北 3 個時段（11/28）", "17:31",
       "2026/11/30 下午-1\n2026/12/02 上午-1\n2026/12/02 全天-1\n2026/12/13 全天-1\n\n範圍：台北"),
    ev("a10", "【檸檬人待換專員】台北 4 天 6 人次（11/28）", "11:01",
       "檸檬人待換專員進度：\n12/06-全天-1\n12/12-下午-2\n02/11-上午-4\n02/16-下午-2，全天-1\n\n統計範圍：台北"),
    ev("a11", "【富邦明細】台北 新增 2 筆（存入 $10,000／支出 $0）", "08:02",
       "存入 2 筆，共 $10,000\n支出 0 筆，共 $0\n工作表新增 2 筆"),
    ev("a12", "【富邦明細】台北 新增 1 筆（存入 $0／支出 $500）", "16:33",
       "存入 0 筆，共 $0\n支出 1 筆，共 $500\n工作表新增 1 筆"),
    ev("a13", "【排程】清空未配班清單中的檸檬人（台北／台中） ✅", "18:03",
       "執行結果：\n台北／清空檸檬人：3 人，10 天有清到資料\n台中／清空檸檬人：未配班清單沒有檸檬人\n\n"
       "✅　lemon_ren_clear（order-system）\n排程時段：2026-11-28 18:00"),
    ev("a14", "【未配班保留單】台北 成立 1 張（11/28）", "16:35",
       "✅ 2027-01-22 上午 09:00-12:00 1人 LC00221495\n❌ 2027-01-23 全天：後台查不到可預約人力\n\n範圍：台北"),
    ev("a15", "【排程】【OP】業績報表更新（op-system app） ✅", "18:12", PERF_18),
    ev("a16", "【排程】業績報表 ✅", "12:03",
       "執行結果：\n⚠️ 缺少寄信設定：NOTIFY_PASSWORD，略過寄信\n\n✅　op_performance_report（op-system）\n排程時段：2026-11-28 12:00"),
]


def records():
    return [dd.to_record(e) for e in EVENTS]


def test_counts_failures_and_invest():
    d = dd.build(records(), DAY)
    assert d.invest == 1 and d.total == 15
    # 新訓退訓台中沒有分頁＝沒有要退款，不算 ❌；客服排程算
    assert d.failed == 1
    assert any("service_all" in f and "APIError" in f for f in d.failures)
    assert any("新訓退訓實境費用：台中沒有要退款" in w for w in d.warnings)


def test_warnings_toml_merged_and_notify_dropped():
    d = dd.build(records(), DAY)
    text = "\n".join(d.warnings)
    assert "toml 警告 1 次" in text
    assert "NOTIFY_PASSWORD" not in text and "secrets env" not in text


def test_perf_latest_and_intraday_change_without_previous():
    d = dd.build(records(), DAY)
    text = "\n".join(d.numbers)
    assert "【業績】截至 18:03" in text
    assert "4,894,116" in text and "65.7%" in text
    # 前一天沒有基準：用當天最早→最後
    assert "【當日增減】08:10→18:03" in text
    assert "+15,200" in text  # 台北 11 月
    assert "【當日訂購】截至 18:03" in text and "（另儲值金 0）" in text


def test_perf_change_against_previous_state():
    prev = dd.decode_state(dd.encode_state(dd.build(records(), DAY)))
    later = [dd.to_record(ev("p", "【排程】業績報表 ✅", "18:12", PERF_18.replace("3,215,200", "3,225,200")
                                .replace("4,894,116", "4,904,116"), day=DAY + dt.timedelta(days=1)))]
    d = dd.build(later, DAY + dt.timedelta(days=1), prev)
    text = "\n".join(d.numbers)
    assert "【當日增減】" in text and "+10,000" in text
    assert "台中" not in text.split("【當日增減】")[1].split("【")[0]  # 沒變動的區不列


def test_alignment_uses_figure_spaces():
    line = dd.vertical_block({"台北": 20_600, "台中": 0, "桃園": 0, "新竹": 0, "高雄": 0, "合計": 20_600})[0]
    assert dd.FIGURE_SPACE in line and "100.0%" in line
    assert dd.money(289_800, 7) == dd.FIGURE_SPACE + dd.PUNCT_SPACE + "289,800"


def test_lemon_grouped_by_slot_and_changes():
    prev = {"lemon": {("11/29", "全天"): 1, ("12/12", "下午"): 2}}
    d = dd.build(records(), DAY, prev)
    text = "\n".join(d.numbers)
    lines = d.numbers[d.numbers.index("【檸檬人待換】台北 4 天 6 人次"):]
    assert lines[1:9] == ["  變動：＋8 人次（日期前標＋）｜－1：11 月 29 全天",
                          "  12 月", "    下午｜12×2", "    全天｜＋6",
                          "  2 月", "    上午｜＋11×4", "    下午｜＋16×2", "    全天｜＋16"]
    first = dd.build(records(), DAY, {})   # 沒有前一天基準：不標＋、不列變動
    assert "    上午｜11×4" in first.numbers and not any("變動" in x for x in first.numbers)


def test_unassigned_fubon_clear():
    text = "\n".join(dd.build(records(), DAY).numbers)
    assert "【未配班剩1人】台北 4 個時段（17:31）" in text
    assert "  12/02 上午、全天" in text and "  12/13 全天" in text
    assert "【富邦】台北 存 2 筆 $10,000／支 1 筆 $500｜台中 無" in text
    assert "【清空檸檬人】台北 3 人，台中 0 人" in text


def test_todo_sections():
    prev = {"unready": ["LC00220718", "LC00216779"]}
    todo = "\n".join(dd.build(records(), DAY, prev).todo)
    assert "LC00208332 洪可欣（待返儲值金）缺儲值金金額（S） ← 新出現" in todo
    assert "已補齊消失：LC00216779" in todo
    assert "評價客訴 1" in todo and "楊靜蘭 LC00219808" in todo
    assert "客服備註 ⚠️ 異動 1 筆" in todo and "黃志忠" in todo
    assert "客人備註 1 筆" in todo and "華固得月" in todo
    assert "✅ 2027-01-22 上午 09:00-12:00 1人 LC00221495" in todo
    assert "後台查不到可預約人力" in todo
    assert "https://" not in todo


def test_render_title_and_sections():
    title, text = dd.render(dd.build(records(), DAY), DAY)
    assert title == "【每日統整】11/28｜15 筆 ✅14 ❌1"
    assert text.startswith("範圍：11/27 19:00～11/28 19:00")
    for head in ("一、總覽", "二、❌ 失敗與 ⚠️ 警告", "三、要人工處理", "四、數字"):
        assert head in text
    assert "另有【投資】1 筆不列入統整" in text


def test_missing_runs_from_expected():
    start, end = dd.window(DAY)
    expected = [("schedule_report", dt.datetime(2026, 11, 28, 1, 0, tzinfo=TZ), "日排程"),
                ("staff_info", dt.datetime(2026, 11, 28, 1, 30, tzinfo=TZ), "工作人員資料"),
                ("rating_complaint_daily", dt.datetime(2026, 11, 28, 7, 0, tzinfo=TZ), "官網評價"),
                ("lemon_ren_clear", dt.datetime(2026, 11, 28, 18, 40, tzinfo=TZ), "清空檸檬人（太晚）")]
    missing = dd.missing_runs(records(), expected, end)
    assert missing == ["01:30 工作人員資料"]


def test_state_roundtrip():
    d = dd.build(records(), DAY)
    state = dd.decode_state(dd.encode_state(d))
    assert state["perf"]["2026/11"]["合計"] == 4_894_116
    assert state["lemon"][("02/11", "上午")] == 4
    assert set(state["unready"]) == {"LC00220718", "LC00208332"}


class FakeService:
    def __init__(self, source, target_id="T", source_id="S"):
        self.store = {source_id: {e["id"]: e for e in source}, target_id: {}}
        self.deleted = []

    def events(self):
        return self

    def list(self, calendarId, timeMin, timeMax, q="", **_kw):
        lo, hi = dt.datetime.fromisoformat(timeMin), dt.datetime.fromisoformat(timeMax)
        items = [e for e in self.store[calendarId].values()
                 if lo <= dd._start(e) < hi and (not q or q in e.get("summary", ""))]
        return _Exec({"items": sorted(items, key=dd._start)})

    def insert(self, calendarId, body, **_kw):
        body = dict(body, id=f"new{len(self.store[calendarId])}")
        self.store[calendarId][body["id"]] = body
        return _Exec(body)

    def update(self, calendarId, eventId, body, **_kw):
        self.store[calendarId][eventId] = dict(body, id=eventId)
        return _Exec(self.store[calendarId][eventId])

    def get(self, calendarId, eventId):
        return _Exec(self.store[calendarId][eventId])

    def delete(self, calendarId, eventId, **_kw):
        self.deleted.append(eventId)
        self.store[calendarId].pop(eventId)
        return _Exec({})


class _Exec:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return self.value


def test_run_writes_then_deletes_and_is_idempotent():
    svc = FakeService(EVENTS)
    out = dd.run(DAY, service=svc, source_id="S", target_id="T", rules=[], is_workday=lambda d: True,
                 log=lambda _t: None)
    assert out["records"] == 16 and out["deleted"] == 16 and out["left"] == 0
    digest = list(svc.store["T"].values())
    assert len(digest) == 1 and digest[0]["summary"].startswith("【每日統整】11/28")
    assert digest[0]["extendedProperties"]["private"]["daily_digest"] == "2026-11-28"
    # 再跑一次：沒有紀錄就不動
    again = dd.run(DAY, service=svc, source_id="S", target_id="T", rules=[], is_workday=lambda d: True,
                   log=lambda _t: None)
    assert again["records"] == 0 and len(svc.store["T"]) == 1


def test_run_dry_run_does_not_write():
    svc = FakeService(EVENTS)
    out = dd.run(DAY, dry_run=True, service=svc, source_id="S", target_id="T", rules=[],
                 is_workday=lambda d: True, log=lambda _t: None)
    assert out["deleted"] == 0 and not svc.store["T"] and len(svc.store["S"]) == 16


def test_registered_in_schedule_settings():
    from tools.scheduling import calendar_record as cr
    from tools.scheduling import schedule_settings as ss

    assert ss.FUNCTIONS["daily_digest"][0] == "scheduled_daily_digest.yml"
    row = next(r for r in ss.DEFAULT_ROWS if r[1] == "daily_digest")
    assert row[3] == "19:00" and row[4] == "每日"
    assert "daily_digest" in cr.SELF_RECORDED_KEYS


def test_failure_text_uses_result_summary_lines():
    """財務排程失敗印的「原因：／失敗：」摘要要出現在每日統整的失敗原因。"""
    rec = dd.to_record(ev("f1", "【排程】【儲值金】完整流程 ❌ 失敗", "00:48",
                          "執行結果：\n原因：Google 每分鐘讀寫上限（429）\n失敗：公式套用失敗\n\n"
                          "❌ 失敗　vip_full_pipeline（tool-system）\n排程時段：2026-12-01 00:40"))
    text = dd.failure_text(rec)
    assert "原因：Google 每分鐘讀寫上限（429）；失敗：公式套用失敗" in text


def test_purge_only_when_day_already_digested():
    svc = FakeService(EVENTS)
    out = dd.purge(DAY, service=svc, source_id="S", target_id="T", log=lambda _t: None)
    assert out == {"found": 0, "deleted": 0} and len(svc.store["S"]) == 16   # 沒統整過不刪
    dd.run(DAY, service=svc, source_id="S", target_id="T", rules=[], is_workday=lambda d: True, log=lambda _t: None)
    svc.store["S"] = {e["id"]: e for e in EVENTS}   # 模擬統整後又被補記回來
    assert dd.purge(DAY, dry_run=True, service=svc, source_id="S", target_id="T", log=lambda _t: None)["deleted"] == 0
    out = dd.purge(DAY, service=svc, source_id="S", target_id="T", log=lambda _t: None)
    assert out["found"] == 16 and out["deleted"] == 16
