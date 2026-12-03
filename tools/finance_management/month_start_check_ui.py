"""【整合執行】月初（1日所有排程）：輸入執行月份（程式換算成上個月的期別）→ 盤點（每個功能 × 各地區）→
沒完成的功能預設打勾（可全選）→ 執行：能在 Tools App 直接做的直接做，要 Mac 的排入本機 Agent。"""
from __future__ import annotations

from datetime import date
from typing import Callable

import pandas as pd
import streamlit as st

from tools.finance_management import month_start_check as chk
from tools.common.execution_month import month_input
from tools.finance_management.batch_ui_common import checked, reset_select_all, select_all_controls

PREFIX = "month_start_check"
RUN_COLUMN = "執行"
DONE_COLUMN = "完成"


def first_day_after(period: str) -> date:
    year, month = int(period[:4]), int(period[4:])
    return date(year + (month == 12), 1 if month == 12 else month + 1, 1)


def _how(row: dict) -> str:
    if row["done"]:
        return row.get("note", "")
    if not row["runnable"]:
        return "已排入本機 Agent／執行中" if any(row["cells"][a][0] == chk.WAIT for a in row["todo"]) else row.get("note", "")
    return {"monthly": "這裡直接跑（只跑沒完成的地區）", "vip": "這裡直接跑（排在結算／預收之後）",
            "fixed": "直接新增到請款記錄", "invoice_update": "讀 Drive 直接更新（沒有鯨躍檔就排入鯨躍下載）",
            "pdf": "排入本機 Agent（要鯨躍驗證碼）",
            "cetustek_download": "排入本機 Agent（全區下載、每區登入一次；下載完自動更新紙本／中獎、台中統編PDF）",
            "fixed_remit": "高雄及學院直接寫台北財報分錄；台中／桃園／新竹勾選「富邦匯款」才排入",
            "fixed_mail": "查信後新增到請款記錄／台北（5／8／10 日排程也會查）",
            "agent": "排入本機 Agent（藍新收退款／發票／帳務勾哪個做哪個，每區登入一次）",
            "cash_gap": "同時勾「藍新發票」：等本機 Agent 查完藍新發票金額再算；沒勾：按執行就直接重算",
            "revenue_batch": "這裡直接補跑未完成地區；⑥–⑩與搬入營收總表＋財報分開執行",
            "statement": "台北／台中排入本機 Agent；其他地區由各區處理"}.get(row["action"], "")


def _saved_ignored(names: list[str], options: list[tuple[str, str, str]]) -> list[str]:
    """已存的不提醒設定（含已完成的項目，multiselect 預設值要完整顯示）。"""
    try:
        values = chk._read_master(chk.IGNORE_SHEET, "A:D")
    except Exception:
        return []
    saved = chk.read_ignored(values)
    return [n for n, (k, _l, a) in zip(names, options) if (k, a) in saved]


def render(create_task: Callable, log: Callable[[str], None], username: str = "", keys=None,
           prefix: str = PREFIX, intro: str = "", collect=None) -> None:
    """keys：只顯示這幾個功能（【整合執行】月初 07:00／09:00 那兩段用）；None＝全部。
    collect：盤點函式（預設月初 collect_rows；每月5日／10日用 collect_mid_rows）。"""
    collect = collect or chk.collect_rows
    is_month_start = collect is chk.collect_rows
    if intro:
        st.info(intro)
    if is_month_start:
        st.caption("每月 1 日要做的所有工作，依功能列出各地區狀態：✅ 完成　❌ 沒完成／失敗　⏳ 排入本機 Agent、執行中　"
                   "— 這區不用做（藍新查無發票算 ❌；確定沒有發票就到「不提醒設定」勾掉）。全部地區都完成會在「完成」欄打 ✅。"
                   "沒完成的功能預設打勾，按「執行」只補做沒完成的地區。"
                   "（1 日 02:00～23:00 排程也會每小時檢查並提醒，固定費用、儲值金彙整沒做會自動補做。）")
    # 2026-12-02 Jenny：填執行月份（12/1 做就填 202612），程式換算成上個月的期別
    _month, period = month_input(f"{prefix}_exec_month", what="期別")
    if st.button("🔍 盤點", key=f"{prefix}_run", type="primary"):
        if not period:
            st.error("執行月份請輸入 YYYYMM，例如 202612")
            return
        # 2026-12-02 Jenny：每月5日／10日（固定費用）只讀請款記錄、各區固定費用匯款，不要顯示月初那串
        loading = ("讀取月排程 Log、儲值金紀錄、藍新／鯨躍紀錄、請款記錄、本機 Agent 任務中…" if is_month_start
                   else "讀取各區行銷費用總表、台北財報分錄、各區財報中…" if keys and "fixed_remit" in keys
                   else "讀取請款記錄／台北（眾點／震旦行／Amazon）中…")
        with st.spinner(loading):
            st.session_state[f"{prefix}_result"] = (period, collect(first_day_after(period), log=log))
        reset_select_all(prefix)

    result = st.session_state.get(f"{prefix}_result")
    if not result or result[0] != period:
        return
    rows = [r for r in result[1] if not keys or r["key"] in keys]
    day = first_day_after(period)
    if keys and tuple(keys) == ("fixed_mail",) and rows and "mail_status" in rows[0]:
        _render_mail_items(rows[0], period, day, create_task, log, username, prefix)
        return
    todo = [r for r in rows if not r["done"]]
    if not todo:
        st.success(f"✅ 期別 {period} 的月初工作全部完成")
        if not keys and is_month_start and st.session_state.get(f"{prefix}_cleared") != period:
            try:
                chk.clear_reminders(day, log=log)  # 全部完成：把之前的月初提醒刪掉
            except Exception as exc:
                st.caption(f"⚠️ 刪除之前的月初提醒失敗：{exc}")
            st.session_state[f"{prefix}_cleared"] = period
    else:
        st.warning(f"期別 {period}：{len(rows)} 個功能，✅ 完成 {len(rows) - len(todo)} 個、還有 **{len(todo)}** 個沒完成"
                   "（可補做的已預設打勾）。")
    override, editor_key = select_all_controls(prefix)
    table = pd.DataFrame([{
        RUN_COLUMN: checked(r["runnable"] and bool(r.get("remind_todo", r["todo"])), override, r["runnable"]),
        "功能": r["label"],
        DONE_COLUMN: "✅ 完成" if r["done"] else "❌ 未完成（不提醒）" if not r.get("remind_todo", r["todo"]) else "❌ 未完成",
        **{area: r["cells"][area][0] for area in chk.AREAS},
        "說明": _how(r),
    } for r in rows])
    edited = st.data_editor(table, hide_index=True, width="stretch", key=editor_key,
                            disabled=[c for c in table.columns if c != RUN_COLUMN])
    with st.expander("🔕 不提醒設定（自己沒辦法完成的項目：盤點照樣顯示 ❌，但行事曆和 1 日每小時檢查不再提醒）"):
        options = chk.ignore_options(rows)
        names = [f"{label}／{area}" for _k, label, area in options]
        current = [n for n, (k, _l, a) in zip(names, options) if any(k == r["key"] and a in r.get("ignored", [])
                                                                     for r in rows)]
        saved = st.session_state.get(f"{prefix}_ignored_saved")
        picked = st.multiselect("不提醒的功能／地區（每個月都適用）", names,
                                default=saved if saved is not None else _saved_ignored(names, options),
                                key=f"{prefix}_ignored")
        if st.button("💾 儲存不提醒設定", key=f"{prefix}_ignored_save"):
            try:
                count = chk.save_ignored([options[names.index(n)] for n in picked])
                st.session_state[f"{prefix}_ignored_saved"] = picked
                st.success(f"已儲存 {count} 項不提醒，請再按一次「盤點」")
                st.session_state.pop(f"{prefix}_result", None)
            except Exception as exc:
                st.error(f"儲存失敗：{exc}")
        if current:
            st.caption("這次盤點沒完成但不提醒：" + "、".join(current))
    with st.expander("各地區明細（日期、筆數、錯誤訊息）"):
        st.dataframe(pd.DataFrame([{"功能": r["label"], **{a: f"{r['cells'][a][0]} {r['cells'][a][1]}".strip()
                                                          for a in chk.AREAS}} for r in rows]),
                     hide_index=True, width="stretch")
    selected = [r for r, flag in zip(rows, edited[RUN_COLUMN]) if flag and r["runnable"]]
    for row in (r for r, flag in zip(rows, edited[RUN_COLUMN]) if flag and not r["runnable"]):
        st.caption(f"「{row['label']}」{'已完成' if row['done'] else '已排入或執行中'}，不會重複執行。")
    if is_month_start:
        st.caption("執行順序：儲值金結算 → 儲值金預收 → 儲值金彙整 → 已退款 → 預收 → 財報營收⑥–⑩ → 搬入營收總表＋財報 → "
                   "固定費用（辦公室租金／管理費）→ 紙本／中獎更新 → "
                   "排入本機 Agent（富邦／元大、台中PDF、藍新、鯨躍、現金缺口）。"
                   "月排程與儲值金要幾分鐘，請勿關閉頁面。")
    remit = False
    if any(r["key"] == "fixed_remit" for r in selected):
        # 2026-12-02 Jenny：各區固定費用的富邦匯款要勾選才排入（不勾只寫高雄及學院分錄）
        remit = st.checkbox("同時排入台中／桃園／新竹富邦匯款給台北（排入本機 Agent，在富邦核對後按確認）",
                            value=False, key=f"{prefix}_remit")
    if st.button(f"▶️ 執行勾選的 {len(selected)} 個功能", key=f"{prefix}_do", disabled=not selected):
        with st.spinner("執行中…"):
            messages = chk.run_rows(selected, day, create_task, log=log, created_by=username or "月初整合執行",
                                    options={"remit": remit})
        for message in messages:
            (st.error if message.startswith("❌") else st.success if message.startswith("✅") else st.info)(message)
        st.caption("本機 Agent 的項目需要一點時間，稍後再按一次「盤點」確認。")
        st.session_state.pop(f"{prefix}_result", None)


MAIL_ITEM_NAMES = {"Amazon Web Services": "Amazon"}


def _render_mail_items(row: dict, period: str, day, create_task, log, username: str, prefix: str) -> None:
    """2026-12-03 Jenny：台北固定費用依項目（眾點／震旦行／Amazon）盤點，不是依地區；勾哪幾項就只查哪幾項的信。"""
    status = row["mail_status"]
    label_month = f"{period[:4]}.{period[4:]}"
    missing = [MAIL_ITEM_NAMES.get(i, i) for i, done in status.items() if not done]
    if missing:
        st.warning(f"期別 {period}：{len(status)} 項，✅ 已新增 {len(status) - len(missing)} 項、還沒新增：{'、'.join(missing)}"
                   "（已預設打勾）。")
    else:
        st.success(f"✅ 期別 {period}：{len(status)} 項都已新增到請款記錄／台北")
    table = pd.DataFrame([{
        RUN_COLUMN: not done,
        "項目": MAIL_ITEM_NAMES.get(item, item),
        "狀態": "✅ 已新增" if done else "❌ 還沒新增",
        "說明": f"請款記錄／台北「{label_month}-{item}」" + ("" if done else "：查信後新增"),
    } for item, done in status.items()])
    edited = st.data_editor(table, hide_index=True, width="stretch", key=f"{prefix}_mail_items",
                            disabled=[c for c in table.columns if c != RUN_COLUMN])
    picked = [item for item, flag in zip(status, edited[RUN_COLUMN]) if flag]
    for item in (i for i in picked if status[i]):
        st.caption(f"「{MAIL_ITEM_NAMES.get(item, item)}」已新增過，執行時會略過，不會重複新增。")
    todo = [i for i in picked if not status[i]]
    if st.button(f"▶️ 查信並新增勾選的 {len(todo)} 項", key=f"{prefix}_mail_do", disabled=not todo):
        with st.spinner("查信中…"):
            messages = chk.run_rows([dict(row, mail_items=todo)], day, create_task, log=log,
                                    created_by=username or "台北固定費用")
        for message in messages:
            (st.error if message.startswith("❌") else st.success if message.startswith("✅") else st.info)(message)
        st.session_state.pop(f"{prefix}_result", None)
