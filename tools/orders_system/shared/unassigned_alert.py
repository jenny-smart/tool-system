# -*- coding: utf-8 -*-
"""未配班提醒：每 30 分鐘讀後台班表，設定的日期區間內某個（日期, 時段組）未配班正式專員
達到提醒人數（預設 2 人），網頁跳視窗提醒。

更新記錄：
2026-12-02
- 保留單人力一起算（Jenny）：區間內已付款的系統保留單（代客保留不算）的正式專員也列入名單，
  未配班＋保留單合計 ≥ 提醒人數就提醒；讀後台有進度條。
- 提醒視窗、頁面狀態列、桌面通知都同時列出日期與人數（例「01/23(六) 上午 2人」）。
- 新增（Jenny）。頁面：function/unassigned_alert_page.py（功能選單「未配班提醒」）。
  · 日期區間可設定多個；提醒人數預設 2（≥ 人數就提醒）。設定存主控表「參數設定」
    （執行系統＝訂單系統、執行功能＝未配班提醒），所有人共用；是否開啟提醒則是各自瀏覽器的事。
  · 未配班的算法沿用 shared/unassigned_staff.py：灰底「未配班」名單，不算檸檬人、晚上時段。
  · 只讀取、不修改後台。
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from shared.unassigned_staff import GROUPS, PERIOD_INFO, _is_lemon, _staff_names, parse_week_unassigned, summarize

SYSTEM, FUNCTION, AREA = "訂單系統", "未配班提醒", "台北"
RANGES_ITEM = "日期區間"
THRESHOLD_ITEM = "提醒人數"
DEFAULT_THRESHOLD = 2
CHECK_MINUTES = 30
PARAM_SHEET = "參數設定"

Range = Tuple[str, str]
_RANGE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})\s*[~～]\s*(\d{4}-\d{2}-\d{2})")


# ---------------------------------------------------------------------------
# 日期區間文字 ⇄ 清單（存在參數設定 E 欄，例「2027-01-22~2027-02-04;2027-02-10~2027-02-12」）
# ---------------------------------------------------------------------------
def clean_ranges(ranges) -> List[Range]:
    """去掉空白／不合法，起訖顛倒就對調，依開始日排序、去重複。"""
    out = set()
    for item in ranges or []:
        try:
            s, e = (date.fromisoformat(str(x)[:10]) for x in item)
        except (TypeError, ValueError):
            continue
        if e < s:
            s, e = e, s
        out.add((s.isoformat(), e.isoformat()))
    return sorted(out)


def parse_ranges(text: str) -> List[Range]:
    return clean_ranges(_RANGE_RE.findall(str(text or "")))


def format_ranges(ranges) -> str:
    return ";".join(f"{s}~{e}" for s, e in clean_ranges(ranges))


def active_days(ranges, today: date) -> List[str]:
    """所有區間（今天以前的去掉）合併後的日期清單。"""
    days = set()
    for s, e in clean_ranges(ranges):
        d, end = max(date.fromisoformat(s), today), date.fromisoformat(e)
        while d <= end:
            days.add(d.isoformat())
            d += timedelta(days=1)
    return sorted(days)


# ---------------------------------------------------------------------------
# 檢查
# ---------------------------------------------------------------------------
Progress = Callable[[float, str], None]


def _week_of(day: str) -> str:
    d = date.fromisoformat(day)
    return (d - timedelta(days=d.weekday())).isoformat()


def scan_days(get_html: Callable[[str], str], days: List[str],
              progress: Progress = lambda _f, _t: None) -> Dict[tuple, Dict[str, int]]:
    """只讀涵蓋到的週（後台一頁一週），每週讀一次；每讀完一週回報進度（0～1）。"""
    if not days:
        return {}
    wanted = set(days)
    weeks = sorted({_week_of(d) for d in days})
    entries: List[Dict] = []
    for i, week in enumerate(weeks, start=1):
        progress((i - 1) / len(weeks), f"讀取班表 {week[5:].replace('-', '/')} 那週（{i}/{len(weeks)}）")
        entries += parse_week_unassigned(get_html(week), week)
    progress(1.0, f"班表 {len(weeks)} 週讀完")
    return {k: v for k, v in summarize(entries).items() if k[0] in wanted and v}


def group_of_period(period: str) -> Optional[str]:
    """保留單時段 → 上午／下午／全天（晚上不算）。"""
    period = re.sub(r"\s+", "", str(period or ""))
    if period in PERIOD_INFO:
        return PERIOD_INFO[period][0]
    m = re.match(r"(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$", period)
    if not m:
        return None
    s, e = int(m.group(1)) + int(m.group(2)) / 60, int(m.group(3)) + int(m.group(4)) / 60
    if s >= 18:
        return None
    if e <= 13:
        return "上午"
    return "下午" if s >= 12 else "全天"


def reserve_summary(rows: List[Dict], days: List[str]) -> Dict[tuple, List[Dict]]:
    """系統保留單 → (date, group) → [{order_no, staff:[正式專員]}]；不算檸檬人。"""
    wanted = set(days)
    out: Dict[tuple, List[Dict]] = {}
    for r in rows or []:
        day, group = str(r.get("service_date") or ""), group_of_period(r.get("period"))
        names = [n for n in _staff_names(r.get("staff")) if not _is_lemon(n)]
        if day in wanted and group and names:
            out.setdefault((day, group), []).append({"order_no": str(r.get("order_no") or ""), "staff": names})
    return out


def find_alerts(summary: Dict[tuple, Dict[str, int]], threshold: int = DEFAULT_THRESHOLD,
                reserves: Optional[Dict[tuple, List[Dict]]] = None) -> List[Dict]:
    """未配班＋保留單正式專員合計 ≥ threshold 的（日期, 時段組）。"""
    threshold = max(1, int(threshold or DEFAULT_THRESHOLD))
    reserves = reserves or {}
    rows = []
    for day, group in sorted(set(summary) | set(reserves), key=lambda k: (k[0], GROUPS.index(k[1]))):
        people = summary.get((day, group)) or {}
        held = reserves.get((day, group)) or []
        held_names = []
        for o in held:
            held_names += [n for n in o["staff"] if n not in people and n not in held_names]
        total = len(people) + len(held_names)
        if total >= threshold:
            rows.append({
                "日期": day, "時段": group, "人數": total, "未配班": len(people), "保留單": len(held_names),
                "未配班專員": "、".join(f"{n}({h}h)" for n, h in sorted(people.items())),
                "保留單專員": "；".join(f"{'、'.join(o['staff'])}（{o['order_no']}）" for o in held),
            })
    return rows


_WEEKDAYS = "一二三四五六日"


def day_label(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d:%m/%d}({_WEEKDAYS[d.weekday()]})"


def label(row: Dict) -> str:
    """「01/23(六) 上午 2人」。"""
    return f"{day_label(row['日期'])} {row['時段']} {row['人數']}人"


def summary_text(rows: List[Dict], limit: int = 0, sep: str = "、") -> str:
    """日期＋人數一起列；limit>0 時超過的寫「…等 N 個時段」。"""
    shown = rows[:limit] if limit else rows
    text = sep.join(label(r) for r in shown)
    return text + (f"{sep}…等 {len(rows)} 個時段" if limit and len(rows) > limit else "")


def _login_getter(env: str, email: str, password: str) -> Callable[[str], str]:
    """每次檢查重新登入（頁面開著好幾小時，舊連線會過期）。不動 memo 的全域設定。"""
    from function import cancel_order as co
    import quick_order as qo

    session, base_url = co._new_logged_in_session(env, email, password)

    def get_html(day: str) -> str:
        resp = session.get(f"{base_url}/schedule", params={"date": day, "staffId": ""},
                           headers=getattr(qo, "HEADERS", {}), allow_redirects=True, timeout=60)
        if resp.status_code != 200:
            raise RuntimeError(f"讀取班表失敗：{day} HTTP {resp.status_code}")
        return resp.text or ""

    return get_html


def _fetch_reserves(env: str, email: str, password: str, days: List[str]) -> List[Dict]:
    """區間內已付款的系統保留單（含「檸檬人勿動」；代客保留不算）。"""
    from function.reserve_cancel import find_reserve_orders
    from function.reserve_optimizer import RESERVE_PHONE_DEFAULT

    return find_reserve_orders(env, email, password, RESERVE_PHONE_DEFAULT, days[0], days[-1],
                               memo_filter="僅系統保留單") or []


def check(env: str, email: str, password: str, ranges, threshold: int, today: date,
          get_html: Optional[Callable[[str], str]] = None, reserve_finder: Optional[Callable] = None,
          progress: Progress = lambda _f, _t: None) -> List[Dict]:
    """進度：登入 5%、班表 5～70%、保留單 70～100%。"""
    days = active_days(ranges, today)
    if not days:
        progress(1.0, "沒有今天以後的日期區間")
        return []
    if get_html is None:
        progress(0.0, "登入後台中…")
        get_html = _login_getter(env, email, password)
    summary = scan_days(get_html, days, lambda f, t: progress(round(0.05 + 0.65 * f, 3), t))
    progress(0.7, "讀取保留單中（逐張看客人備註，會久一點）…")
    reserves = reserve_summary((reserve_finder or _fetch_reserves)(env, email, password, days), days)
    progress(1.0, "完成")
    return find_alerts(summary, threshold, reserves)


# ---------------------------------------------------------------------------
# 設定（主控表「參數設定」：A 執行系統／B 執行功能／C 區域／D 項目／E 值／F 啟用／G 說明）
# ---------------------------------------------------------------------------
def _cell(row: list, idx: int) -> str:
    return str(row[idx]).strip() if idx < len(row) else ""


def _worksheet():
    from shared.unassigned_settings import _master

    return _master().worksheet(PARAM_SHEET)


def parse_settings(values: List[list]) -> Dict:
    out = {"ranges": [], "threshold": DEFAULT_THRESHOLD}
    for row in values[1:]:
        if (_cell(row, 0), _cell(row, 1)) != (SYSTEM, FUNCTION) or _cell(row, 5).upper() == "FALSE":
            continue
        item, value = _cell(row, 3), _cell(row, 4)
        if item == RANGES_ITEM:
            out["ranges"] = parse_ranges(value)
        elif item == THRESHOLD_ITEM:
            try:
                out["threshold"] = max(1, int(float(value)))
            except ValueError:
                pass
    return out


def load_settings(worksheet_factory: Callable = None) -> Dict:
    return parse_settings((worksheet_factory or _worksheet)().get_all_values())


def save_settings(ranges, threshold: int, worksheet_factory: Callable = None) -> None:
    threshold = int(threshold)
    if threshold < 1:
        raise ValueError("提醒人數至少 1 人")
    ws = (worksheet_factory or _worksheet)()
    values = ws.get_all_values()
    items = {RANGES_ITEM: (format_ranges(ranges), "未配班提醒頁面設定（可多個，分號分隔）"),
             THRESHOLD_ITEM: (str(threshold), "未配班提醒頁面設定（同一時段未配班 ≥ 幾人就提醒）")}
    updates, appends = [], []
    for item, (value, note) in items.items():
        row_no = next((i for i, row in enumerate(values[1:], start=2)
                       if (_cell(row, 0), _cell(row, 1), _cell(row, 3)) == (SYSTEM, FUNCTION, item)), None)
        if row_no:
            updates.append({"range": f"E{row_no}:F{row_no}", "values": [[value, "TRUE"]]})
        else:
            appends.append([SYSTEM, FUNCTION, AREA, item, value, "TRUE", note, ""])
    if updates:
        ws.batch_update(updates, value_input_option="RAW")
    if appends:
        ws.append_rows(appends, value_input_option="RAW")
