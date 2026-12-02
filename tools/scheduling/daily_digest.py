"""每日統整（2026-11-29 Jenny）：每天 19:00 把「排程記錄」行事曆前一天 19:00～今天 19:00 的紀錄
整理成一則【每日統整】寫到「檸檬工作排程」行事曆，確認寫入成功後刪除原始紀錄。

由主控表「排程設定」的 daily_digest 派送（scheduled_daily_digest.yml），改時間到主控表改。
原本由 Claude 排程每天做，2026-11-29 Jenny 決定改寫在 tool-system。

統整內容：
  一、總覽            筆數、✅／❌、應執行但沒紀錄（依「排程設定」推算這段時間該跑的功能）
  二、失敗與警告      ❌ 失敗原因＋GitHub 連結；⚠️ 同類合併（toml、NOTIFY_PASSWORD 等不列）
  三、要人工處理      清潔異動未備妥／盤點、富邦待處理、評價、客人備註、保留單、金額期間檢查、週末提醒…
  四、數字            業績（直式對齊＋佔比）、當日增減、當日訂購、富邦、未配班剩1人、檸檬人待換、清空檸檬人

比較基準（業績、檸檬人、未備妥）存在前一天【每日統整】事件的 extendedProperties，不用再解析文字。

執行：python -m tools.scheduling.daily_digest [--date YYYY-MM-DD] [--dry-run]
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

TZ = ZoneInfo("Asia/Taipei")
FUNCTION_KEY = "daily_digest"
DIGEST_CALENDAR_ENV = "DAILY_DIGEST_CALENDAR_ID"
# 「檸檬工作排程」（jenny@lemonclean.com.tw 擁有，共用給 jenny@hers.com.tw 查看）
DEFAULT_DIGEST_CALENDAR_ID = "c_125a339f032787821e8a8251a505c4764539377b4798ce2a7470156eee2c1627@group.calendar.google.com"
TITLE = "【每日統整】"
CUTOFF = dt.time(19, 0)
EVENT_MINUTES = 30
REGIONS = ("台北", "台中", "桃園", "新竹", "高雄")
PROP_DAY, PROP_PERF, PROP_LEMON, PROP_UNREADY = "daily_digest", "digest_perf", "digest_lemon", "digest_unready"

# Google 日曆是比例字型：數字空格（U+2007）跟數字同寬、標點空格（U+2008）跟逗號同寬，才對得齊
FIGURE_SPACE, PUNCT_SPACE = " ", " "

# 自己記行事曆的功能（成功時沒有【排程】紀錄）：標題前綴 → 功能代號
SELF_RECORD_PREFIX = {
    "【評價客訴】": "rating_complaint_daily",
    "【評價預約】": "rating_booking_daily",
    "【儲值金客服備註空白】": "stored_value_notice_daily",
    "【客人備註】": "customer_memo_daily",
    "【檸檬人待換專員】": "lemon_ren_count",
    "【金額期間檢查】": "price_period_check",
    "【未配班剩1人】": "unassigned_staff_record",
    "【未配班保留單】": "unassigned_reserve_create",
    "【富邦明細】": "fubon_statement",
}
# 不檢查「應執行但沒紀錄」：有資料才記、排入 Mac 等 Agent、或本身就是這支
NOT_EXPECTED = {FUNCTION_KEY, "fubon_statement", "yuanta_statement", "recruit_104_weekly", "atm_unpaid",
                "month_start_queue", "fixed_expense_remit", "mof_serial", "gmail_401"}

_KEY_LINE_RE = re.compile(r"^(?:✅|❌|⚠️|⏭|❔)\ufe0f?[ 　]*(?:失敗|逾時|取消|啟動失敗|略過|待處理)?[ 　]*([a-z0-9_]+)（")
_SLOT_RE = re.compile(r"排程時段：(\d{4}-\d{2}-\d{2} \d{2}:\d{2})")
_GITHUB_RE = re.compile(r"GitHub：(\S+)")
_PERF_RE = re.compile(r"(本月|次月)（(\d{4})/(\d{2})）業績[^：]*：(.+?)；合計\s*([\d,]+)")
_ORDER_RE = re.compile(r"當日訂購（[^）]*?(?:截至\s*(\d{1,2}:\d{2}))?）(已付款|待付款)：(.+?)；合計\s*([\d,]+)"
                       r"(?:（另儲值金\s*([\d,]+)）)?")
_REGION_AMOUNT_RE = re.compile(r"(台北|台中|桃園|新竹|高雄)\s*([\d,]+)")
_FUBON_TITLE_RE = re.compile(r"【富邦明細】(\S+)\s")
_FUBON_IN_RE = re.compile(r"存入\s*(\d+)\s*筆，共\s*\$([\d,]+)")
_FUBON_OUT_RE = re.compile(r"支出\s*(\d+)\s*筆，共\s*\$([\d,]+)")
_UNASSIGNED_RE = re.compile(r"^(\d{4})/(\d{2})/(\d{2})\s*(上午|下午|全天|晚上)-(\d+)")
_LEMON_RE = re.compile(r"^(\d{2}/\d{2})-(.+)$")
_LEMON_SLOT_RE = re.compile(r"(上午|下午|全天|晚上)-(\d+)")
_CLEAR_RE = re.compile(r"(台北|台中)／清空檸檬人：(?:(\d+)\s*人|未配班清單沒有檸檬人)")
_UNREADY_RE = re.compile(r"\[(\S+?)\]\s*(\S+)\s+(LC\d+)（([^）]*)）(.+?)（第(\d+)列）")
_UNREADY_CHECK_RE = re.compile(r"【(\S+?)】未備妥：第(\d+)列\s*(LC\d+)（([^）]*)）(.+)$")
_URL_RE = re.compile(r"https?://\S+")
_LC_RE = re.compile(r"LC\d{6,}")

TOML_TEXT = "secrets TOML 注入失敗"
DROP_WARNINGS = ("NOTIFY_PASSWORD", "secrets env 注入失敗")


# ── 資料結構 ─────────────────────────────────────────

@dataclass
class Record:
    """排程記錄行事曆的一則事件。"""
    id: str
    title: str
    start: dt.datetime
    lines: list[str]

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


@dataclass
class Digest:
    total: int = 0
    ok: int = 0
    failed: int = 0
    invest: int = 0
    missing: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    todo: list[str] = field(default_factory=list)
    numbers: list[str] = field(default_factory=list)
    perf: dict = field(default_factory=dict)        # {"2026/11": {"台北": n, ..., "合計": n}}
    lemon: dict = field(default_factory=dict)       # {("12/06", "全天"): 1}
    unready: dict = field(default_factory=dict)     # {"LC...": "說明"}


# ── 讀行事曆 ─────────────────────────────────────────

def _start(event: dict) -> dt.datetime:
    start = event.get("start") or {}
    if "dateTime" in start:
        return dt.datetime.fromisoformat(start["dateTime"].replace("Z", "+00:00")).astimezone(TZ)
    return dt.datetime.fromisoformat(start.get("date", "1970-01-01")).replace(tzinfo=TZ)


def to_record(event: dict) -> Record:
    lines = [ln.rstrip() for ln in str(event.get("description") or "").replace("\r", "").split("\n")]
    return Record(id=event.get("id", ""), title=str(event.get("summary") or ""), start=_start(event),
                  lines=[ln for ln in lines if ln.strip()])


def list_events(service, calendar_id: str, start: dt.datetime, end: dt.datetime, q: str = "") -> list[dict]:
    items, page = [], None
    while True:
        params = dict(calendarId=calendar_id, timeMin=start.isoformat(), timeMax=end.isoformat(),
                      singleEvents=True, orderBy="startTime", maxResults=250, pageToken=page)
        if q:
            params["q"] = q
        resp = service.events().list(**params).execute()
        items += resp.get("items", [])
        page = resp.get("nextPageToken")
        if not page:
            return items


def window(day: dt.date) -> tuple[dt.datetime, dt.datetime]:
    end = dt.datetime.combine(day, CUTOFF, TZ)
    return end - dt.timedelta(days=1), end


# ── 格式 ─────────────────────────────────────────────

def _int(text) -> int:
    try:
        return int(str(text).replace(",", "").strip() or 0)
    except ValueError:
        return 0


def money(value: int, width_digits: int = 7, sign: bool = False) -> str:
    """千分位金額，靠右補到 width_digits 位數（缺的數字補 U+2007、缺的逗號補 U+2008）。"""
    text = f"{abs(value):,}"
    if sign:
        text = ("+" if value >= 0 else "-") + text
    elif value < 0:
        text = "-" + text
    digits = sum(c.isdigit() or c in "+-" for c in text)
    commas = text.count(",")
    need_commas = (width_digits - 1) // 3
    return FIGURE_SPACE * max(0, width_digits - digits) + PUNCT_SPACE * max(0, need_commas - commas) + text


def percent(part: int, total: int) -> str:
    text = f"{(part / total * 100) if total else 0:.1f}%"
    return FIGURE_SPACE * max(0, 6 - len(text)) + text


def vertical_block(values: dict, with_share: bool = True, sign: bool = False, only_changed: bool = False,
                   total_suffix: str = "") -> list[str]:
    total = values.get("合計", sum(values.get(r, 0) for r in REGIONS))
    width = max(7, max((len(str(abs(v))) for v in list(values.values()) + [total]), default=7))
    lines = []
    for region in REGIONS:
        value = values.get(region, 0)
        if only_changed and not value:
            continue
        line = f"  {region}  {money(value, width, sign)}"
        if with_share:
            line += "  " + percent(value, total)
        lines.append(line)
    lines.append(f"  合計  {money(total, width, sign)}{total_suffix}")
    return lines


def group_slots(pairs: Iterable[tuple[str, str]]) -> list[str]:
    """[(MM/DD, 時段)] → 同一天合併一行；只有「全天」的多天合併成一行。"""
    by_day: dict[str, list[str]] = {}
    for day, slot in pairs:
        by_day.setdefault(day, [])
        if slot not in by_day[day]:
            by_day[day].append(slot)
    order = {"上午": 0, "下午": 1, "全天": 2, "晚上": 3}
    lines, full_only = [], []
    for day in sorted(by_day):
        slots = sorted(by_day[day], key=lambda s: order.get(s, 9))
        if slots == ["全天"]:
            full_only.append(day)
        else:
            lines.append(f"  {day} {'、'.join(slots)}")
    if full_only:
        lines.append(f"  {'、'.join(full_only)} 全天")
    return lines


def _lemon_sort_key(day: str, today: dt.date) -> tuple:
    month, mday = (int(x) for x in day.split("/"))
    year = today.year + (1 if month < today.month - 1 else 0)
    return (year, month, mday)


SLOTS = ("上午", "下午", "全天", "晚上")


def _lemon_months(keys: Iterable[tuple[str, str]], today: dt.date) -> list[tuple[str, list[tuple[str, str]]]]:
    """[(MM/DD, 時段)] → [("1 月", [(MM/DD, 時段)…])]，月份由近到遠。"""
    by_month: dict[tuple, list] = {}
    for day, slot in keys:
        y, m, _d = _lemon_sort_key(day, today)
        by_month.setdefault((y, m), []).append((day, slot))
    return [(f"{m} 月", by_month[(y, m)]) for (y, m) in sorted(by_month)]


def lemon_lines(counts: dict, today: dt.date, old: Optional[dict] = None) -> list[str]:
    """2026-12-02 Jenny 嫌亂：依月份分組、月份下依時段一行，日期只寫幾號（2 人以上「日×人數」）；
    比前一天多的日期前面標「＋」，不再另列一長串變動。"""
    lines = []
    for month, keys in _lemon_months(counts, today):
        lines.append(f"  {month}")
        for slot in SLOTS:
            days = sorted((d for d, s in keys if s == slot), key=lambda d: _lemon_sort_key(d, today))
            if not days:
                continue
            parts = []
            for d in days:
                n = counts[(d, slot)]
                mark = "＋" if old is not None and n > old.get((d, slot), 0) else ""
                parts.append(f"{mark}{int(d[3:])}" + (f"×{n}" if n > 1 else ""))
            lines.append(f"    {slot}｜{'、'.join(parts)}")
    return lines


def lemon_change(counts: dict, old: dict, today: dt.date) -> str:
    """一行摘要：「＋25 人次（日期前標＋）｜－3：1 月 5 上午、12 下午」；減少的已不在清單上，才列出日期。"""
    plus = sum(max(0, v - old.get(k, 0)) for k, v in counts.items())
    gone = {k: v - counts.get(k, 0) for k, v in old.items() if v > counts.get(k, 0)}
    parts = []
    if plus:
        parts.append(f"＋{plus} 人次（日期前標＋）")
    if gone:
        items = []
        for month, keys in _lemon_months(gone, today):
            days = sorted(keys, key=lambda k: (_lemon_sort_key(k[0], today), SLOTS.index(k[1]) if k[1] in SLOTS else 9))
            items.append(f"{month} " + "、".join(f"{int(d[3:])} {s}" + (f"×{gone[(d, s)]}" if gone[(d, s)] > 1 else "")
                                                for d, s in days))
        parts.append(f"－{sum(gone.values())}：" + "；".join(items))
    return "｜".join(parts)


# ── 解析各類紀錄 ─────────────────────────────────────

def is_invest(rec: Record) -> bool:
    return rec.title.startswith("【排程】【投資】")


def record_key(rec: Record) -> str:
    for line in rec.lines:
        m = _KEY_LINE_RE.match(line.strip())
        if m:
            return m.group(1)
    for prefix, key in SELF_RECORD_PREFIX.items():
        if rec.title.startswith(prefix):
            return key
    return ""


def record_slot(rec: Record) -> Optional[dt.datetime]:
    m = _SLOT_RE.search(rec.text)
    if m:
        return dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
    return None


def is_failed(rec: Record) -> bool:
    return "❌" in rec.title or (rec.title.startswith("【排程】") and "⚠️ 取消" in rec.title)


def trainee_no_data(rec: Record) -> bool:
    """新訓退訓實境費用：某區名冊沒有分頁（沒有要退款）而失敗，不算異常（2026-11-28 Jenny）。"""
    return record_key(rec) == "field_trainee_fee" and "Unable to parse range" in rec.text


def result_lines(rec: Record) -> list[str]:
    """【排程】事件「執行結果：」到空行之間的內容。"""
    out = []
    started = False
    for line in rec.lines:
        if line.startswith("執行結果"):
            started = True
            continue
        if started:
            if line.startswith(("失敗的步驟", "排程時段", "執行：", "GitHub：")) or _KEY_LINE_RE.match(line.strip()):
                break
            out.append(line.strip())
    return out


def failure_text(rec: Record) -> str:
    # 「原因：…」「失敗：…」是財務排程失敗時印的結果摘要（tools/scheduled_finance/runner.py 的 📋 行）
    reasons = [ln.lstrip("❌ ").strip() for ln in result_lines(rec)
               if ln.startswith(("❌", "原因：", "失敗：")) and "Process completed" not in ln
               and "執行失敗：" not in ln and "本次" not in ln]
    when = (record_slot(rec) or rec.start).strftime("%H:%M")
    name = rec.title.replace("【排程】", "").replace("❌ 失敗", "").replace("❌", "").strip()
    link = _GITHUB_RE.search(rec.text)
    reason = "；".join(reasons[:2]) or "見 GitHub 執行紀錄"
    line = f"- ❌ {when} {name} {record_key(rec)}：{_URL_RE.sub('', reason)[:160]}"
    return line + (f"\n  {link.group(1)}" if link else "")


def collect_warnings(records: list[Record]) -> list[str]:
    counts: dict[str, int] = {}
    toml = 0
    for rec in records:
        if not rec.title.startswith("【排程】"):
            continue
        for line in result_lines(rec):
            if not line.startswith("⚠️"):
                continue
            if TOML_TEXT in line:
                toml += 1
                continue
            if any(t in line for t in DROP_WARNINGS) or "未備妥" in line:
                continue
            text = _URL_RE.sub("", line).strip()
            counts[text] = counts.get(text, 0) + 1
    out = [f"- {t}" + (f"（{n} 次）" if n > 1 else "") for t, n in counts.items()]
    if toml:
        out.append(f"- ⚠️ toml 警告 {toml} 次（不影響結果）")
    return out


def parse_perf(records: list[Record]) -> tuple[dict, Optional[dt.datetime], list[dt.datetime]]:
    """最後一次有各區金額的業績報表：({"2026/11": {...}}, 時間, [每次有金額的時間])。"""
    snapshots = []
    for rec in records:
        found = {}
        for m in _PERF_RE.finditer(rec.text):
            month = f"{m.group(2)}/{m.group(3)}"
            values = {r: _int(v) for r, v in _REGION_AMOUNT_RE.findall(m.group(4))}
            values["合計"] = _int(m.group(5))
            found[month] = values
        if found:
            at = re.search(r"業績（截至\s*\d{1,2}/\d{1,2}\s+(\d{1,2}):(\d{2})）", rec.text)
            when = rec.start.replace(hour=int(at.group(1)), minute=int(at.group(2))) if at else rec.start
            snapshots.append((when, found))
    if not snapshots:
        return {}, None, []
    return snapshots[-1][1], snapshots[-1][0], [s[0] for s in snapshots]


def first_perf(records: list[Record]) -> dict:
    for rec in records:
        found = {}
        for m in _PERF_RE.finditer(rec.text):
            values = {r: _int(v) for r, v in _REGION_AMOUNT_RE.findall(m.group(4))}
            values["合計"] = _int(m.group(5))
            found[f"{m.group(2)}/{m.group(3)}"] = values
        if found:
            return found
    return {}


def parse_orders(records: list[Record]) -> tuple[dict, str]:
    """最後一次「當日訂購」：({"已付款": {...,"儲值金": n}}, 截至時間)。"""
    result, at = {}, ""
    for rec in records:
        found = {}
        for m in _ORDER_RE.finditer(rec.text):
            values = {r: _int(v) for r, v in _REGION_AMOUNT_RE.findall(m.group(3))}
            values["合計"] = _int(m.group(4))
            values["儲值金"] = _int(m.group(5) or 0)
            found[m.group(2)] = values
            at = m.group(1) or rec.start.strftime("%H:%M")
        if found:
            result = found
    return result, at


def parse_fubon(records: list[Record]) -> dict:
    totals: dict[str, list[int]] = {}
    for rec in records:
        if not rec.title.startswith("【富邦明細】"):
            continue
        m = _FUBON_TITLE_RE.match(rec.title)
        region = m.group(1) if m else "台北"
        t = totals.setdefault(region, [0, 0, 0, 0])
        if (mi := _FUBON_IN_RE.search(rec.text)):
            t[0] += int(mi.group(1)); t[1] += _int(mi.group(2))
        if (mo := _FUBON_OUT_RE.search(rec.text)):
            t[2] += int(mo.group(1)); t[3] += _int(mo.group(2))
    return totals


def parse_unassigned(records: list[Record]) -> tuple[list[tuple[str, str]], Optional[dt.datetime], str]:
    last = [r for r in records if r.title.startswith("【未配班剩1人】")]
    if not last:
        return [], None, ""
    rec = last[-1]
    pairs = []
    for line in rec.lines:
        m = _UNASSIGNED_RE.match(line.strip())
        if m:
            pairs.append((f"{m.group(2)}/{m.group(3)}", m.group(4)))
    region = "台北" if "台北" in rec.title else rec.title.replace("【未配班剩1人】", "").split(" ")[0]
    return pairs, rec.start, region


def parse_lemon(records: list[Record]) -> tuple[dict, str]:
    last = [r for r in records if r.title.startswith("【檸檬人待換專員】")]
    if not last:
        return {}, ""
    rec = last[-1]
    counts = {}
    for line in rec.lines:
        m = _LEMON_RE.match(line.strip())
        if not m:
            continue
        for slot, n in _LEMON_SLOT_RE.findall(m.group(2)):
            counts[(m.group(1), slot)] = counts.get((m.group(1), slot), 0) + int(n)
    return counts, rec.title.replace("【檸檬人待換專員】", "").split("（")[0].strip()


def parse_clear(records: list[Record]) -> dict:
    """{"台北": [08:00 人數, 12:30, 18:00]}"""
    out: dict[str, list[str]] = {}
    for rec in records:
        if "清空未配班清單中的檸檬人" not in rec.title:
            continue
        for region, n in _CLEAR_RE.findall(rec.text):
            out.setdefault(region, []).append(n or "0")
    return out


def parse_unready(records: list[Record]) -> dict:
    """{訂單編號: 說明}：取最後一則「清潔異動未備妥」，沒有就用清潔異動每日檢查的結果。"""
    notices = [r for r in records if r.title.startswith("清潔異動未備妥")]
    out = {}
    if notices:
        for line in notices[-1].lines:
            m = _UNREADY_RE.search(line)
            if m:
                region, kind, order, name, missing, row = m.groups()
                out[order] = f"[{region}] 第{row}列 {order} {name}（{kind}）{missing.strip()}"
        return out
    checks = [r for r in records if "清潔異動每日檢查" in r.title]
    for line in (checks[-1].lines if checks else []):
        m = _UNREADY_CHECK_RE.search(line)
        if m:
            region, row, order, kind, missing = m.groups()
            out[order] = f"[{region}] 第{row}列 {order}（{kind}）{missing.strip()}"
    return out


def _body_lines(rec: Record, skip_zero: bool = True) -> list[str]:
    """通知型事件內容：去掉網址、區間、說明文字，保留項目。"""
    out, region = [], ""
    for line in rec.lines:
        text = _URL_RE.sub("", line).strip()
        if not text or text.startswith(("區間", "條件", "範圍", "統計範圍", "打開 Tools App", "補齊資料後", "（無異動")):
            continue
        if text.startswith("■"):
            region = text.lstrip("■ ").split("：")[0]
            continue
        header = re.match(r"^【(台北|台中|桃園|新竹|高雄)】(.*)$", text)
        if header:
            region = header.group(1)
            if not header.group(2).strip() or re.match(r"^\s*\d+\s*筆$", header.group(2)):
                continue
            text = header.group(2).strip()
        if text.startswith("□"):
            continue
        if skip_zero and re.search(r"：\s*0 筆$|新增 0 筆|貼入 0 筆", text):
            continue
        out.append((f"[{region}] " if region and not text.startswith("[") else "") + text)
    return out


# ── 應執行但沒紀錄 ───────────────────────────────────

def expected_slots(rules, start: dt.datetime, end: dt.datetime, is_workday) -> list[tuple[str, dt.datetime, str]]:
    from tools.scheduling import schedule_settings as ss

    out = []
    when = start
    while when < end:
        for rule in ss.due(rules, when, is_workday):
            if rule.key in NOT_EXPECTED or not rule.record_calendar or rule.key.startswith("invest_"):
                continue
            if len(rule.times) > 6:
                continue  # 高頻（每 N 分鐘／每小時）不逐次檢查
            out.append((rule.key, when, rule.name))
        when += dt.timedelta(minutes=10)
    return out


def missing_runs(records: list[Record], expected: list[tuple[str, dt.datetime, str]], end: dt.datetime) -> list[str]:
    found_slots: set[tuple[str, dt.datetime]] = set()
    found_times: dict[str, list[dt.datetime]] = {}
    for rec in records:
        key = record_key(rec)
        if not key:
            continue
        slot = record_slot(rec)
        if slot:
            found_slots.add((key, slot))
        found_times.setdefault(key, []).append(rec.start)
    missing = []
    used: set[tuple[str, dt.datetime]] = set()
    for key, slot, name in expected:
        if slot + dt.timedelta(minutes=40) > end:   # 還來不及跑完
            continue
        if (key, slot) in found_slots:
            continue
        # 自己記行事曆的功能沒有排程時段：用「時段後 90 分鐘內有紀錄」判斷
        hit = next((t for t in found_times.get(key, []) if slot - dt.timedelta(minutes=5) <= t <= slot + dt.timedelta(minutes=90)
                    and (key, t) not in used), None)
        if hit:
            used.add((key, hit))
            continue
        missing.append(f"{slot:%H:%M} {name}")
    return missing


# ── 組統整 ───────────────────────────────────────────

def build(records: list[Record], day: dt.date, prev: Optional[dict] = None,
          expected: Optional[list] = None) -> Digest:
    start, end = window(day)
    prev = prev or {}
    d = Digest()
    business = [r for r in records if not is_invest(r)]
    d.invest = len(records) - len(business)
    d.total = len(business)
    for rec in business:
        if is_failed(rec) and not trainee_no_data(rec):
            d.failed += 1
            d.failures.append(failure_text(rec))
    d.ok = d.total - d.failed
    if expected is not None:
        d.missing = missing_runs(business, expected, end)

    d.warnings = collect_warnings(business)
    for rec in business:
        if is_failed(rec) and trainee_no_data(rec):
            regions = "、".join(sorted(set(re.findall(r"(台北|台中)\s*新訓退訓實境費用失敗", rec.text)))) or "某區"
            d.warnings.insert(0, f"- ⚠️ 新訓退訓實境費用：{regions}沒有要退款，不算異常")

    # 三、要人工處理
    d.unready = parse_unready(business)
    if d.unready:
        d.todo.append(f"- 清潔異動未備妥 {len(d.unready)} 筆：")
        for order, text in d.unready.items():
            mark = " ← 新出現" if prev.get("unready") is not None and order not in prev["unready"] else ""
            d.todo.append(f"  ・{text}{mark}")
    for order in (prev.get("unready") or []):
        if order not in d.unready:
            d.todo.append(f"  ・已補齊消失：{order}")
    for prefix, label in (("【清潔異動】盤點", "清潔異動盤點可執行"), ("【富邦銀行】", "富邦銀行待處理"),
                          ("本日內部請款已付款", "內部請款已付款"), ("本日清潔異動已回寫", "清潔異動已回寫")):
        recs = [r for r in business if r.title.startswith(prefix)]
        if recs:
            items = [ln for ln in _body_lines(recs[-1])
                     if not re.search(r"：\s*0\s*筆", ln) and not ln.startswith(("未備妥／需人工", "20"))]
            d.todo.append(f"- {label}：")
            d.todo += [f"  ・{ln}" for ln in items]
    counts = []
    for prefix, label in (("【評價客訴】", "評價客訴"), ("【評價預約】", "評價預約"),
                          ("【儲值金客服備註空白】", "儲值金客服備註空白")):
        recs = [r for r in business if r.title.startswith(prefix)]
        if not recs:
            continue
        n = sum(_int(x) for x in re.findall(r"(\d+) 筆", recs[-1].title))
        counts.append(f"{label} {n}")
        if n:
            counts_items = [ln for ln in _body_lines(recs[-1]) if _LC_RE.search(ln)]
            d.todo += [f"  ・{label}：{ln}" for ln in counts_items]
    if counts:
        d.todo.append("- " + "｜".join(counts))
    memo = [r for r in business if r.title.startswith("【客人備註】")]
    if memo:
        lines = [ln for ln in _body_lines(memo[-1]) if _LC_RE.search(ln)]
        changes = [ln for ln in lines if "⚠️" in ln]
        notes = [ln for ln in lines if "⚠️" not in ln]
        if changes:
            d.todo.append(f"- 客服備註 ⚠️ 異動 {len(changes)} 筆：")
            d.todo += [f"  ・{ln}" for ln in changes]
        if notes:
            d.todo.append(f"- 客人備註 {len(notes)} 筆：")
            d.todo += [f"  ・{ln}" for ln in notes]
    reserve_items, reserve_seen = [], set()
    for rec in business:
        if rec.title.startswith("【未配班保留單】") or "未配班成立保留單" in rec.title:
            for ln in rec.lines:
                t = ln.strip()
                if t.startswith(("✅ 20", "❌ 20", "🗑️")) and t not in reserve_seen:
                    reserve_seen.add(t)
                    reserve_items.append(t)
    if reserve_items:
        d.todo.append("- 未配班保留單：")
        d.todo += [f"  ・{t}" for t in reserve_items]
    elif any(r.title.startswith("【未配班保留單】") for r in business):
        d.todo.append("- 未配班保留單：成立 0 張")
    price = [r for r in business if r.title.startswith("【金額期間檢查】")]
    if price:
        items = [ln for ln in _body_lines(price[-1]) if _LC_RE.search(ln) or ln.startswith(("⚠️", "❌"))]
        head = price[-1].title.replace("【金額期間檢查】", "").strip()
        d.todo.append(f"- 金額期間檢查：{head}" if not items else "- 金額期間檢查 ⚠️：")
        d.todo += [f"  ・{ln}" for ln in items]
    for rec in business:
        if "週末" in rec.title and "提醒" in rec.title:
            m = re.search(r"FINISH\s*(.+)", rec.text)
            if m:
                d.todo.append(f"- 週末提醒：{m.group(1).strip()}")

    # 四、數字
    perf, perf_at, perf_times = parse_perf(business)
    d.perf = perf
    n = d.numbers
    if perf:
        n.append(f"【業績】截至 {perf_at:%H:%M}")
        for month in sorted(perf):
            n.append(f"{int(month[5:])} 月")
            n += vertical_block(perf[month])
        base, label = prev.get("perf") or {}, "【當日增減】"
        if not base and len(perf_times) > 1:
            base = first_perf(business)
            label = f"【當日增減】{perf_times[0]:%H:%M}→{perf_at:%H:%M}"
        if base:
            block = []
            for month in sorted(perf):
                if month not in base:
                    continue
                diff = {r: perf[month].get(r, 0) - base[month].get(r, 0) for r in REGIONS}
                diff["合計"] = perf[month].get("合計", 0) - base[month].get("合計", 0)
                if any(diff.values()):
                    block.append(f"{int(month[5:])} 月")
                    block += vertical_block(diff, with_share=False, sign=True, only_changed=True)
            n.append(label if block else f"{label}無變動")
            n += block
        else:
            n.append("【當日增減】前一天無金額，明天起可比較")
    else:
        n.append("【業績】今日報表沒有金額")
    orders, order_at = parse_orders(business)
    if orders:
        n.append(f"【當日訂購】截至 {order_at}")
        for kind in ("已付款", "待付款"):
            if kind in orders:
                n.append(kind)
                n += vertical_block(orders[kind], total_suffix=f"（另儲值金 {orders[kind].get('儲值金', 0):,}）")
    fubon = parse_fubon(business)
    if fubon:
        parts = [f"{r} 存 {v[0]} 筆 ${v[1]:,}／支 {v[2]} 筆 ${v[3]:,}" for r, v in fubon.items()]
        if "台中" not in fubon:
            parts.append("台中 無")
        n.append("【富邦】" + "｜".join(parts))
    pairs, un_at, region = parse_unassigned(business)
    if un_at:
        n.append(f"【未配班剩1人】{region} {len(pairs)} 個時段（{un_at:%H:%M}）")
        n += group_slots(pairs)
    lemon, lemon_head = parse_lemon(business)
    d.lemon = lemon
    if lemon_head:
        n.append(f"【檸檬人待換】{lemon_head}")
        old = prev.get("lemon")
        if old is not None:
            change = lemon_change(lemon, old, day)
            n.append(f"  變動：{change}" if change else "  變動：無")
        n += lemon_lines(lemon, day, old)
    clear = parse_clear(business)
    if clear:
        n.append("【清空檸檬人】" + "，".join(f"{r} {'／'.join(v)} 人" for r, v in clear.items()))
    return d


def render(d: Digest, day: dt.date) -> tuple[str, str]:
    start, end = window(day)
    title = f"{TITLE}{day.month}/{day.day}｜{d.total} 筆 ✅{d.ok} ❌{d.failed}"
    lines = [f"範圍：{start:%m/%d %H:%M}～{end:%m/%d %H:%M}", "", "一、總覽",
             f"- 共 {d.total} 筆、✅ {d.ok}、❌ {d.failed}" + (f"（另有【投資】{d.invest} 筆不列入統整）" if d.invest else "")]
    if d.missing:
        lines.append("- ⚠️ 應執行但沒紀錄：" + "、".join(d.missing))
    lines += ["", "二、❌ 失敗與 ⚠️ 警告"] + (d.failures + d.warnings or ["- 無"])
    lines += ["", "三、要人工處理"] + (d.todo or ["- 無"])
    lines += ["", "四、數字"] + d.numbers
    return title, "\n".join(lines)


# ── 比較基準（存在統整事件的 extendedProperties）────

def encode_state(d: Digest) -> dict:
    perf = ";".join(f"{m}:" + ",".join(str(v.get(r, 0)) for r in REGIONS + ("合計",)) for m, v in sorted(d.perf.items()))
    lemon = ",".join(f"{k[0]}{k[1]}{v}" for k, v in sorted(d.lemon.items()))
    return {PROP_PERF: perf[:1000], PROP_LEMON: lemon[:1000], PROP_UNREADY: ",".join(d.unready)[:1000]}


def decode_state(props: dict) -> dict:
    out = {}
    if props.get(PROP_PERF):
        perf = {}
        for part in props[PROP_PERF].split(";"):
            month, _, values = part.partition(":")
            nums = [_int(x) for x in values.split(",")]
            perf[month] = dict(zip(REGIONS + ("合計",), nums))
        out["perf"] = perf
    if PROP_LEMON in props:
        out["lemon"] = {(m.group(1), m.group(2)): int(m.group(3))
                        for m in re.finditer(r"(\d{2}/\d{2})(上午|下午|全天|晚上)(\d+)", props.get(PROP_LEMON, ""))}
    if PROP_UNREADY in props:
        out["unready"] = [x for x in props.get(PROP_UNREADY, "").split(",") if x]
    return out


def previous_state(service, calendar_id: str, day: dt.date) -> dict:
    start, _end = window(day - dt.timedelta(days=1))
    events = list_events(service, calendar_id, start, start + dt.timedelta(days=1, hours=1), q=TITLE)
    for event in reversed(events):
        props = (event.get("extendedProperties") or {}).get("private") or {}
        if props.get(PROP_DAY) == (day - dt.timedelta(days=1)).isoformat():
            return decode_state(props)
    return {}


# ── 主程式 ───────────────────────────────────────────

def digest_calendar_id() -> str:
    from tools.common.google_auth import _oauth_value

    return (_oauth_value(DIGEST_CALENDAR_ENV) or "").strip() or DEFAULT_DIGEST_CALENDAR_ID


def run(day: Optional[dt.date] = None, dry_run: bool = False, service=None, source_id: str = "",
        target_id: str = "", rules=None, is_workday=None, log: Callable[[str], None] = print) -> dict:
    today = dt.datetime.now(TZ).date()
    flush = day is None or day == today   # 補跑以前的日子不補記，免得把已統整過的 run 又記回來
    day = day or today
    start, end = window(day)
    if service is None and not dry_run and flush:
        # 先把截止前已完成、記錄器還沒記到的 run 補記進來（之後記錄器不再記截止前的 run，避免刪後重記）
        try:
            from tools.scheduling import calendar_record

            calendar_record.record(now=min(dt.datetime.now(TZ), end + dt.timedelta(hours=1)), floor=start, log=log)
        except Exception as exc:
            log(f"⚠️ 統整前補記排程紀錄失敗：{exc}")
    if service is None:
        from tools.orders_system import calendar_notify

        source_id = source_id or calendar_notify.notice_calendar_id()
        service = calendar_notify._calendar_service(source_id)
    target_id = target_id or digest_calendar_id()

    records = [to_record(e) for e in list_events(service, source_id, start, end)]
    if not records:
        log(f"⚠️ {start:%m/%d %H:%M}～{end:%m/%d %H:%M} 排程記錄沒有任何紀錄，未建立統整、未刪除")
        return {"records": 0, "deleted": 0}
    if rules is None:
        from tools.scheduling import schedule_settings as ss

        rules, _ok = ss.load_rules(log=log)
    if is_workday is None:
        from tools.common.tw_holidays import is_workday as is_workday  # noqa: PLW0127
    expected = expected_slots(rules, start, end, is_workday)
    prev = previous_state(service, target_id, day)
    digest = build(records, day, prev, expected)
    title, text = render(digest, day)
    if dry_run:
        log(title)
        log(text)
        return {"records": len(records), "deleted": 0, "title": title, "text": text}

    body = {
        "summary": title, "description": text,
        "start": {"dateTime": end.isoformat(), "timeZone": "Asia/Taipei"},
        "end": {"dateTime": (end + dt.timedelta(minutes=EVENT_MINUTES)).isoformat(), "timeZone": "Asia/Taipei"},
        "reminders": {"useDefault": False, "overrides": []},
        "extendedProperties": {"private": {PROP_DAY: day.isoformat(), **encode_state(digest)}},
    }
    existing = [e for e in list_events(service, target_id, end, end + dt.timedelta(minutes=1), q=TITLE)
                if ((e.get("extendedProperties") or {}).get("private") or {}).get(PROP_DAY) == day.isoformat()]
    if existing:
        event = service.events().update(calendarId=target_id, eventId=existing[0]["id"], body=body,
                                        sendUpdates="none").execute()
    else:
        event = service.events().insert(calendarId=target_id, body=body, sendUpdates="none").execute()
    check = service.events().get(calendarId=target_id, eventId=event["id"]).execute()
    if check.get("description") != text:
        raise RuntimeError("統整事件讀回內容不一致，未刪除原始紀錄")
    log(f"✅ 已建立 {title}")
    if digest.missing:  # 應執行但沒紀錄＝排程沒被觸發：Mac 跳視窗（2026-12-01 Jenny）
        try:
            from tools.scheduling import alerts

            alerts.add("schedule_missing", f"【排程沒跑】{len(digest.missing)} 個",
                       "\n".join([f"{day:%m/%d} 應該跑但沒有紀錄：", *digest.missing[:20], "",
                                   "處理：到 Tools App 補跑，或確認排程設定"]), log=log)
        except Exception as exc:
            log(f"⚠️ 排程沒跑提醒建立失敗：{exc}")

    deleted, errors = 0, []
    for rec in records:
        try:
            service.events().delete(calendarId=source_id, eventId=rec.id, sendUpdates="none").execute()
            deleted += 1
        except Exception as exc:  # 已被刪除等，單筆失敗不影響其他
            errors.append(f"{rec.title}：{exc}")
    left = list_events(service, source_id, start, end)
    log(f"✅ 刪除排程記錄 {deleted} 筆" + (f"，⚠️ 仍有 {len(left)} 筆未刪除" if left else ""))
    for err in errors[:5]:
        log(f"⚠️ 刪除失敗：{err[:150]}")
    purged = 0
    if flush:  # 前一天已統整、事後又被補記回來的殘留紀錄一併清掉（前一天沒統整就不刪）
        try:
            purged = purge(day - dt.timedelta(days=1), service=service, source_id=source_id,
                           target_id=target_id, log=log)["deleted"]
        except Exception as exc:
            log(f"⚠️ 清除前一天殘留紀錄失敗：{exc}")
    return {"records": len(records), "deleted": deleted, "left": len(left), "title": title, "purged": purged}


def purge(day: dt.date, dry_run: bool = False, service=None, source_id: str = "", target_id: str = "",
          log: Callable[[str], None] = print) -> dict:
    """刪掉「已統整過的那天」範圍內殘留的排程紀錄（統整後才補記回來的重複紀錄）。
    該天的【每日統整】不存在就不刪。（2026-12-02 Jenny：清 12/1 被重記的紀錄）"""
    start, end = window(day)
    if service is None:
        from tools.orders_system import calendar_notify

        source_id = source_id or calendar_notify.notice_calendar_id()
        service = calendar_notify._calendar_service(source_id)
    target_id = target_id or digest_calendar_id()
    done = [e for e in list_events(service, target_id, end, end + dt.timedelta(minutes=1), q=TITLE)
            if ((e.get("extendedProperties") or {}).get("private") or {}).get(PROP_DAY) == day.isoformat()]
    if not done:
        log(f"⚠️ {day} 沒有【每日統整】，不刪除（請先統整這天）")
        return {"found": 0, "deleted": 0}
    events = list_events(service, source_id, start, end)
    log(f"{start:%m/%d %H:%M}～{end:%m/%d %H:%M} 殘留 {len(events)} 筆（已統整：{done[0].get('summary', '')}）")
    for e in events:
        log(f"  {_start(e):%m/%d %H:%M} {e.get('summary', '')}")
    deleted = 0
    if not dry_run:
        for e in events:
            try:
                service.events().delete(calendarId=source_id, eventId=e["id"], sendUpdates="none").execute()
                deleted += 1
            except Exception as exc:
                log(f"⚠️ 刪除失敗：{e.get('summary', '')}：{exc}")
        log(f"✅ 已刪除 {deleted} 筆")
    return {"found": len(events), "deleted": deleted}


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="每日統整排程記錄 → 檸檬工作排程")
    parser.add_argument("--date", help="統整日 YYYY-MM-DD（預設今天）")
    parser.add_argument("--dry-run", action="store_true", help="只印出統整，不寫入、不刪除")
    parser.add_argument("--purge", action="store_true",
                        help="只刪 --date 那天（已統整過）範圍內殘留的排程紀錄，不重新統整")
    args = parser.parse_args(argv)
    day = dt.date.fromisoformat(args.date) if args.date else None
    if args.purge:
        if not day:
            parser.error("--purge 需要 --date")
        purge(day, dry_run=args.dry_run)
        return
    run(day=day, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
