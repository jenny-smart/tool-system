# -*- coding: utf-8 -*-
"""未配班提醒頁（功能選單「未配班提醒」）＋全域提醒（ordersapp 每頁都會呼叫 render_watcher）。

變更紀錄
- 2026-12-02：日期區間改成一列一個日期區間選擇器（＋新增／刪除）；讀後台顯示進度條；
  提醒內容不再重複列一長串文字，表格字放大；保留單人力一起列入、合計 ≥ 提醒人數就提醒。
- 2026-12-02：視窗、狀態列、桌面通知同時顯示日期與人數（例「01/23(六) 上午 2人」）。
- 2026-12-02：新增（Jenny）。每 30 分鐘讀後台班表，設定的日期區間（可多個）內某時段未配班正式專員
  ≥ 提醒人數（預設 2）就跳視窗；瀏覽器允許的話也發桌面通知。邏輯在 shared/unassigned_alert.py。
  · 開啟後切到其他功能也會繼續檢查（網頁分頁要開著、帳密要填著）。
  · 開啟狀態記在網址（?ua=1），重新整理後仍開著；設定存主控表「參數設定」，大家共用。
"""
from __future__ import annotations

import html
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import streamlit as st
import streamlit.components.v1 as components

from shared import unassigned_alert as ua

TZ = ZoneInfo("Asia/Taipei")
_ON, _LAST, _RESULT, _ERROR, _SETTINGS = "ua_on", "ua_last_check", "ua_result", "ua_error", "ua_settings"


def _html(content: str, height: int) -> None:
    """有 st.iframe（新版）就用，沒有退回 components.html。"""
    if hasattr(st, "iframe"):
        st.iframe(content, height=max(1, height))
    else:
        components.html(content, height=height)


# ---------------------------------------------------------------------------
# 開關（session＋網址 ?ua=1）
# ---------------------------------------------------------------------------
def is_on() -> bool:
    if _ON not in st.session_state:
        st.session_state[_ON] = str(st.query_params.get("ua", "")) == "1"
    return bool(st.session_state[_ON])


def _set_on(value: bool) -> None:
    st.session_state[_ON] = value
    st.session_state.pop(_LAST, None)  # 開啟後立刻檢查一次
    if value:
        st.query_params["ua"] = "1"
    elif "ua" in st.query_params:
        del st.query_params["ua"]


def _settings(refresh: bool = False) -> dict:
    if refresh or _SETTINGS not in st.session_state:
        try:
            st.session_state[_SETTINGS] = ua.load_settings()
        except Exception as exc:
            st.session_state.setdefault(_SETTINGS, {"ranges": [], "threshold": ua.DEFAULT_THRESHOLD})
            st.session_state[_ERROR] = f"讀取主控表「參數設定」失敗：{type(exc).__name__}: {exc}"
    return st.session_state[_SETTINGS]


# ---------------------------------------------------------------------------
# 檢查＋跳窗
# ---------------------------------------------------------------------------
def _run_check(env: str, email: str, password: str, now: datetime) -> list:
    """讀後台時顯示進度條，讀完就收掉。"""
    settings = _settings(refresh=True)
    st.session_state[_LAST] = now
    bar = st.progress(0.0, text="準備檢查…")
    try:
        rows = ua.check(env, email.strip(), password.strip(), settings["ranges"], settings["threshold"], now.date(),
                        progress=lambda f, t: bar.progress(min(1.0, max(0.0, f)), text=f"🔔 未配班提醒：{t}"))
        st.session_state[_RESULT] = rows
        st.session_state.pop(_ERROR, None)
        return rows
    except Exception as exc:
        st.session_state[_ERROR] = f"檢查失敗：{type(exc).__name__}: {exc}"
        return []
    finally:
        bar.empty()


def _browser_notify(rows: list, stamp: str) -> None:
    """瀏覽器允許的話發桌面通知（分頁在背景也看得到）；不允許就算了，畫面上的視窗照樣會跳。"""
    body = ua.summary_text(rows, limit=6, sep="\n")
    _html(f"""<script>
      // {stamp}
      try {{
        const P = window.parent;
        if ("Notification" in P && P.Notification.permission === "granted") {{
          new P.Notification("🔔 未配班提醒", {{ body: {json.dumps(body, ensure_ascii=False)}, requireInteraction: true }});
        }}
      }} catch (e) {{}}
    </script>""", 1)


_TABLE_CSS = """<style>
.ua-table{width:100%;border-collapse:collapse;font-size:17px;line-height:1.5}
.ua-table th{background:#FFF3C4;text-align:left;padding:8px 10px;border-bottom:2px solid #F5C518;white-space:nowrap}
.ua-table td{padding:8px 10px;border-bottom:1px solid #E5E5EA;vertical-align:top}
.ua-table tr:nth-child(even) td{background:#FFFDF5}
.ua-table td.num{text-align:center;white-space:nowrap}
.ua-table td.total{font-weight:700;font-size:19px;color:#B45309}
.ua-table td.day{white-space:nowrap;font-weight:700}
</style>"""


def table_html(rows: list) -> str:
    """字大一點的表格：日期（星期）／時段／合計／未配班／保留單／名單。"""
    def esc(v) -> str:
        return html.escape(str(v if v is not None else ""))

    head = "".join(f"<th>{h}</th>" for h in ("日期", "時段", "合計", "未配班", "保留單", "未配班專員", "保留單專員"))
    body = "".join(
        "<tr>"
        f"<td class='day'>{esc(ua.day_label(r['日期']))}</td><td class='num'>{esc(r['時段'])}</td>"
        f"<td class='num total'>{esc(r['人數'])}</td><td class='num'>{esc(r.get('未配班', r['人數']))}</td>"
        f"<td class='num'>{esc(r.get('保留單', 0))}</td>"
        f"<td>{esc(r.get('未配班專員', '')) or '—'}</td><td>{esc(r.get('保留單專員', '')) or '—'}</td>"
        "</tr>" for r in rows)
    return f"{_TABLE_CSS}<table class='ua-table'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _headline(rows: list, threshold: int) -> str:
    return f"有 **{len(rows)}** 個時段未配班＋保留單 ≥ {threshold} 人（不算檸檬人）"


def _show_dialog(rows: list, threshold: int) -> None:
    @st.dialog("🔔 未配班提醒", width="large")
    def _dlg():
        st.warning(_headline(rows, threshold))
        st.markdown(table_html(rows), unsafe_allow_html=True)
        st.write("")
        if st.button("我知道了", key="ua_ack", width="stretch"):
            st.rerun()

    _dlg()


def _status_line(now: datetime) -> str:
    last = st.session_state.get(_LAST)
    if not last:
        return "🔔 未配班提醒已開啟：準備檢查…"
    rows = st.session_state.get(_RESULT) or []
    nxt = last + timedelta(minutes=ua.CHECK_MINUTES)
    found = ua.summary_text(rows, limit=8) if rows else "沒有達提醒人數的時段"
    return f"🔔 未配班提醒已開啟｜{last:%H:%M} 檢查：{found}｜下次約 {nxt:%H:%M}"


def render_watcher(backend_email: str, backend_password: str, env: str) -> None:
    """每頁都呼叫；開啟時每分鐘看一下是否到了 30 分鐘，到了才真的讀後台。"""
    if not is_on():
        return

    @st.fragment(run_every=timedelta(seconds=60))
    def _watch():
        now = datetime.now(TZ)
        if not (backend_email.strip() and backend_password.strip()):
            st.caption("🔔 未配班提醒已開啟，但要先填後台帳號密碼才能檢查。")
            return
        last = st.session_state.get(_LAST)
        if last is None or now - last >= timedelta(minutes=ua.CHECK_MINUTES) - timedelta(seconds=30):
            rows = _run_check(env, backend_email, backend_password, now)
            if rows:
                _browser_notify(rows, now.isoformat())
                _show_dialog(rows, _settings()["threshold"])
        st.caption(_status_line(now))
        if st.session_state.get(_ERROR):
            st.caption(f"⚠️ {st.session_state[_ERROR]}")

    _watch()


# ---------------------------------------------------------------------------
# 設定頁
# ---------------------------------------------------------------------------
def _range_rows(settings: dict) -> list:
    """頁面上正在編輯的區間（每列有自己的 id，刪除時其他列的日期不會跑掉）。"""
    if "ua_rows" not in st.session_state:
        st.session_state.ua_rows = [{"id": i, "start": date.fromisoformat(s), "end": date.fromisoformat(e)}
                                    for i, (s, e) in enumerate(settings["ranges"])]
        st.session_state.ua_next_id = len(st.session_state.ua_rows)
    return st.session_state.ua_rows


def _picked(value, row: dict) -> tuple:
    """date_input 區間：只點了開始日時當成單日。"""
    if isinstance(value, (list, tuple)):
        if len(value) >= 2 and value[0] and value[1]:
            return value[0], value[1]
        if len(value) == 1 and value[0]:
            return value[0], value[0]
        return row["start"], row["end"]
    return (value, value) if value else (row["start"], row["end"])


def _render_ranges(settings: dict) -> list:
    rows = _range_rows(settings)
    today = date.today()
    picked = []
    for n, row in enumerate(rows, start=1):
        c1, c2 = st.columns([6, 1], vertical_alignment="bottom")
        with c1:
            value = st.date_input(f"區間 {n}（點開始日，再點結束日）", value=(row["start"], row["end"]),
                                  format="YYYY/MM/DD", key=f"ua_rng_{row['id']}")
        s, e = _picked(value, row)
        row["start"], row["end"] = min(s, e), max(s, e)
        with c2:
            if st.button("🗑️ 刪除", key=f"ua_del_{row['id']}", width="stretch"):
                st.session_state.ua_rows = [r for r in rows if r["id"] != row["id"]]
                st.rerun()
        days = (row["end"] - row["start"]).days + 1
        st.caption(f"　{ua.day_label(row['start'].isoformat())}～{ua.day_label(row['end'].isoformat())}，共 {days} 天"
                   + ("（已過，不會檢查）" if row["end"] < today else ""))
        picked.append((row["start"], row["end"]))
    if not rows:
        st.info("還沒有日期區間，按下方「＋ 新增區間」。")
    if st.button("＋ 新增區間", key="ua_add"):
        start = max([today] + [r["end"] for r in rows]) + timedelta(days=1)
        rows.append({"id": st.session_state.ua_next_id, "start": start, "end": start + timedelta(days=13)})
        st.session_state.ua_next_id += 1
        st.rerun()
    return picked


def render(backend_email: str, backend_password: str, env: str) -> None:
    st.markdown("### 🔔 未配班提醒")
    st.caption(f"每 {ua.CHECK_MINUTES} 分鐘讀後台班表灰底「未配班」名單與系統保留單（不算檸檬人、晚上時段、代客保留），"
               "日期區間內同一天同一時段（上午／下午／全天）未配班＋保留單 ≥ 提醒人數就跳視窗。只讀取、不修改後台。")
    settings = _settings()

    st.markdown("**① 提醒設定**（存主控表「參數設定」，大家共用）")
    picked = _render_ranges(settings)
    threshold = st.number_input("提醒人數（同一時段未配班＋保留單 ≥ 幾人）", min_value=1, max_value=20,
                                value=int(settings["threshold"]), step=1, key="ua_threshold")
    if st.button("💾 儲存設定", key="ua_save", type="primary"):
        ranges = ua.clean_ranges(picked)
        try:
            ua.save_settings(ranges, int(threshold))
            st.session_state[_SETTINGS] = {"ranges": ranges, "threshold": int(threshold)}
            st.session_state.pop(_LAST, None)
            st.success("已儲存：" + ("、".join(f"{s}～{e}" for s, e in ranges) or "（沒有日期區間）")
                       + f"；≥ {int(threshold)} 人提醒")
        except Exception as exc:
            st.error(f"儲存失敗：{exc}")

    st.markdown("**② 在這個瀏覽器開啟提醒**")
    on = st.toggle(f"開啟（每 {ua.CHECK_MINUTES} 分鐘檢查）", value=is_on(), key="ua_toggle")
    if on != is_on():
        _set_on(on)
        st.rerun()
    st.caption("開啟後切到其他功能也會繼續檢查；這個網頁分頁要開著、上方後台帳密要填著。"
               "網址會加上 ?ua=1，重新整理或用書籤開啟時仍是開啟狀態。")
    _html("""
      <button id="ask" style="padding:.45rem .9rem;border:1.5px solid #F5C518;border-radius:10px;
        background:#FFFBEA;font-size:14px;cursor:pointer">允許桌面通知（分頁在背景也看得到）</button>
      <span id="st" style="font-size:13px;color:#666;margin-left:.5rem"></span>
      <script>
        const P = window.parent, st = document.getElementById("st");
        const show = () => { try { st.textContent = "目前：" + ({granted:"已允許", denied:"已封鎖（請到瀏覽器網站設定開啟）",
          default:"尚未允許"}[P.Notification.permission] || P.Notification.permission); }
          catch (e) { st.textContent = "這個瀏覽器不支援桌面通知，仍會跳出網頁視窗"; } };
        document.getElementById("ask").onclick = async () => {
          try { await P.Notification.requestPermission(); } catch (e) {}
          show(); };
        show();
      </script>""", 48)

    st.markdown("**③ 立即檢查**")
    if st.button("立即檢查一次", key="ua_check_now"):
        if not (backend_email.strip() and backend_password.strip()):
            st.warning("請先在上方填後台帳號密碼。")
        else:
            rows = _run_check(env, backend_email, backend_password, datetime.now(TZ))
            if st.session_state.get(_ERROR):
                st.error(st.session_state[_ERROR])
            elif rows:
                st.warning(_headline(rows, _settings()["threshold"]))
                st.markdown(table_html(rows), unsafe_allow_html=True)
            else:
                st.success("設定的日期區間內，沒有時段達到提醒人數。")
