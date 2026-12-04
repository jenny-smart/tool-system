"""【整合執行】清潔異動已備妥：盤點 → 勾選 → 一次排入本機 Agent → 回寫系統。"""
from __future__ import annotations

from datetime import datetime
from typing import Callable
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from tools.finance_management import change_order_batch as batch
from tools.finance_management.batch_ui_common import checked, reset_select_all, select_all_controls
from tools.common.area_defaults import CHANGE_ORDER_DEFAULT_AREAS, default_areas

STATE_KEY = "change_order_batch_items"
RUN_COLUMN = "執行"


def _rows(items: list[dict], override=None) -> pd.DataFrame:
    return pd.DataFrame([
        {
            RUN_COLUMN: checked(bool(item["actions"]), override, bool(item["actions"])),
            "地區": item["region"],
            "列號": item["row"],
            "狀態": item["status"],
            "細項": item["detail"],
            "訂單編號": item["order_no"],
            "客人": item["customer"],
            "付款方式": item["payway"],
            "金額": item["amount"],
            "進度": "、".join(item["progress"]),
            "本次動作": "、".join(batch.ACTIONS[a][0] for a in item["actions"]),
            "未備妥（缺資料）": "、".join(item["missing"]),
            "需人工": "；".join(item["manual"]),
            "後台備註": item["note"],
        }
        for item in items
    ])


def render(create_task: Callable, log: Callable[[str], None], username: str = "") -> None:
    st.caption(
        "只處理登記日期 2026/10/16 以後的列。盤點時會補 T（匯款金額）、Z（未稅金額）公式；"
        "缺的資料（ATM 退款銀行代碼／帳號 P／Q 除外）自檸檬後台補齊空白格；"
        "待退款／待收款付款方式為 ATM 會同步補進 ATM 工作表（同訂單同金額不重複）；"
        "待收款開立發票同【鯨躍發票】開立發票（沿用訂單發票設定，需人工按下一步及儲存）；"
        "二聯改三聯（C 或 K 欄有「三聯」）在這裡直接執行：全額折讓原票＋開新三聯發票（需人工按下一步及儲存）。"
    )
    regions = st.multiselect("地區", batch.REGIONS,
                             default=default_areas(batch.REGIONS, CHANGE_ORDER_DEFAULT_AREAS), key="change_order_batch_regions")
    c_scan, c_fill = st.columns([1, 1])
    if c_scan.button("🔍 盤點", key="change_order_batch_scan", type="primary", use_container_width=True):
        # 盤點也會先補資料（同「清潔異動補資料」），執行中逐步顯示進度
        st.session_state.pop(f"{STATE_KEY}_from", None)
        st.session_state.pop(STATE_KEY, None)
        items = _run_with_progress("盤點", lambda fill_log, progress: batch.scan(regions, log=fill_log, progress=progress), log)
        if items is not None:
            st.session_state[STATE_KEY] = items
        reset_select_all("change_order_batch")
    # 2026-12 Jenny：不要預覽，直接補資料（後台：ATM／信用卡收款與退款時間、加收發票、折讓單號碼、改開發票；
    # ATM 工作表回填 M／AC；補 K／T／Z 公式；ATM 待收款／待退款同步 ATM 工作表）。每日 07:50 排程也會跑
    if c_fill.button("🧩 清潔異動補資料", key="change_order_fill_run", use_container_width=True,
                     help="自檸檬後台補齊空白格（P／Q 除外）、依 ATM 工作表回填收款／退款時間、補 K／T／Z 公式、"
                          "ATM 待退款／待收款同步 ATM 工作表"):
        items = _run_with_progress("清潔異動補資料",
                                   lambda fill_log, progress: batch.fill_and_sync(regions, log=fill_log, progress=progress), log)
        if items is not None:
            st.info(f"仍未備妥 {sum(1 for i in items if i['missing'])} 列；要看最新清單請按「盤點」")

    items = st.session_state.get(STATE_KEY)
    if items is None:
        _offer_scheduled_result()
        return
    source = st.session_state.get(f"{STATE_KEY}_from")
    if source:
        st.info(f"📋 以下是 {source} 排程盤點的結果，可直接勾選執行；要最新資料請按「盤點」重新讀取。")
    if not items:
        st.success("沒有需要處理的列 🎉")
        return

    sync_only = st.checkbox(
        "📝 僅回寫系統（只列出 B 欄已完成或資料已處理好、尚未回寫的列；不執行折讓單、退款、儲值金等動作）",
        value=False, key="change_order_batch_sync_only_mode")
    if sync_only:
        items = [item for item in items if item["actions"] == ["sync"]]
        if not items:
            st.info("沒有需要回寫系統的列。")
            return

    runnable = [item for item in items if item["actions"]]
    missing = [item for item in items if item["missing"] and not item["actions"]]
    manual = [item for item in items if not item["actions"] and not item["missing"]]
    if sync_only:
        st.markdown(f"共 **{len(items)}** 列可回寫系統。")
    else:
        st.markdown(f"共 **{len(items)}** 列：可自動執行 **{len(runnable)}** 列、"
                    f"未備妥（缺資料）**{len(missing)}** 列、需人工 **{len(manual)}** 列。")
    override, editor_key = select_all_controls("change_order_batch")
    edited = st.data_editor(
        _rows(items, override),
        hide_index=True,
        width="stretch",
        disabled=[c for c in _rows(items[:1]).columns if c != RUN_COLUMN],
        key=f"{editor_key}_{'sync' if sync_only else 'all'}",
    )
    selected = [item for item, flag in zip(items, edited[RUN_COLUMN]) if flag and item["actions"]]
    for item in (item for item, flag in zip(items, edited[RUN_COLUMN]) if flag and not item["actions"]):
        st.warning(f"{item['region']} 第 {item['row']} 列（{item['status']}）沒有可自動執行的動作，勾選不會執行："
                   f"{blocked_reason(item)}")

    if sync_only:
        if st.button(f"▶️ 回寫勾選的 {len(selected)} 筆", key="change_order_batch_run", disabled=not selected):
            _sync_now(selected, log)
        return

    counts = {}
    for item in selected:
        for action in item["actions"]:
            counts[action] = counts.get(action, 0) + 1
    if counts:
        st.write("本次會執行：" + "、".join(f"{batch.ACTIONS[a][0]} {n} 筆" for a, n in counts.items()))
    if any("triplicate" in item["actions"] for item in selected):
        # 2026-11-24 Jenny：二聯改三聯一律預設開立折讓單（全額），要作廢再手動切換
        st.radio("二聯改三聯：原發票處理方式", ["開立折讓單（全額）", "作廢原發票"], horizontal=True,
                 key="change_order_triplicate_action",
                 help="同【鯨躍發票】二聯改三聯：先作廢或全額折讓原二聯發票，再開新三聯發票（新票由你按下一步及儲存）")
    if any("correction" in item["actions"] for item in selected):
        st.caption("修正發票金額：原發票一律全額折讓（鯨躍原票金額需與 S 欄相同），再以原發票設定開立 K 欄修正金額的新發票（新票由你按下一步及儲存）")
    do_sync = st.checkbox("執行完後回寫系統（B 欄已完成、AE 尚未更新系統的列）", value=True,
                          key="change_order_batch_sync")
    st.caption("整批排成一筆本機 Agent 任務，逐區依序執行：① 鯨躍開立折讓單＋開立發票（含車馬費發票）＋二聯改三聯／修正發票金額（發票每筆需人工按下一步及儲存）"
               "→ ② 退款：信用卡登入藍新、ATM 登入富邦（需手機核准）→ ③ 檸檬後台儲值金 → 回寫系統。"
               "某列一步失敗就不做該列後面的步驟，其他列照常執行；回寫完成會在 Jenny 行事曆留一筆紀錄。")

    if st.button("▶️ 執行勾選的動作", key="change_order_batch_run", disabled=not selected):
        agent_items = [item for item in selected if set(item["actions"]) - {"sync"}]
        if agent_items:
            notes: list[str] = []

            def capture(text: str) -> None:
                notes.append(str(text))
                log(text)

            batch.queue_actions(selected, do_sync, create_task, created_by=username or "清潔異動整合執行", log=capture,
                                prepare_invoices=_prepare_invoices, prepare_triplicates=_prepare_triplicates)
            dropped = [n for n in notes if "未排入" in n]
            for note in dropped:  # 開立發票／二聯改三聯／修正發票金額組資料失敗：這一步沒排進去，一定要讓人看到
                st.warning(note)
            st.success("已排入本機 Agent，請到下方查看執行進度；完成後可再按一次「盤點」確認。"
                       + ("（上面黃色訊息的項目沒有排入）" if dropped else ""))
            st.session_state.pop(STATE_KEY, None)
        elif do_sync:
            _sync_now(selected, log)


def _run_with_progress(title: str, run: Callable, log: Callable[[str], None]):
    """2026-12 Jenny：按下去先清掉上次結果，執行中逐區逐步顯示進度，跑完標示完成時間及寫入項目。
    run(fill_log, progress) 回傳盤點結果；失敗回傳 None。"""
    lines: list[str] = []
    status = st.status(f"{title}執行中…", expanded=True)

    def fill_log(text: str) -> None:
        lines.append(str(text))
        log(text)
        if "補齊" in text or "ATM 工作表" in text or "回填" in text or "公式" in text or str(text).startswith(("⚠️", "❌")):
            status.write(f"✏️ {text}")

    def progress(text: str) -> None:
        status.write(f"⏳ {text}" if text.endswith("…") or "開始" in text else f"✅ {text}")

    try:
        items = run(fill_log, progress)
    except Exception as exc:
        status.update(label=f"{title}失敗：{exc}", state="error", expanded=True)
        return None
    written = [line for line in lines if "已自檸檬後台補齊" in line or "已依 ATM 工作表回填" in line
               or "已同步 ATM 工作表" in line or "已補 K／T／Z 公式" in line]
    errors = [line for line in lines if line.startswith(("⚠️", "❌"))]
    if not written:
        status.write("沒有需要補的資料")
    done_at = datetime.now(ZoneInfo("Asia/Taipei")).strftime("%H:%M:%S")
    status.update(label=f"{title}已完成（{done_at}）：補資料寫入 {len(written)} 項、仍未備妥 {sum(1 for i in items if i['missing'])} 列",
                  state="error" if errors else "complete", expanded=not items or bool(written or errors))
    return items


def blocked_reason(item: dict) -> str:
    """勾選了但沒有可執行動作的列：說明原因（缺資料、需人工、或進度上已在等待）。"""
    reasons = item["missing"] + item["manual"] + item["progress"]
    return "；".join(reasons) or "目前沒有需要執行的動作"


def _prepare_invoices(region: str, rows: list[int]) -> None:
    """同【鯨躍發票】開立發票：依訂單發票設定組資料排入 Payload，由整合執行任務在該區鯨躍步驟開立。"""
    from tools.invoice_center import ui as invoice_ui

    invoice_ui.prepare_pending_invoices(region, rows)


def _prepare_triplicates(region: str, rows: list[int], kind: str = "triplicate") -> dict:
    """同【鯨躍發票】二聯改三聯：讀檸檬後台組新三聯發票資料；回傳 {列號: 計畫}，失敗的列略過並顯示原因。
    kind="correction"：修正發票金額（原票一律全額折讓，再以原發票設定開修正金額的新發票）。"""
    from tools.invoice_center.config import get_area_options
    from tools.invoice_center.triplicate import prepare, source_candidate, validate_source
    from tools.lemon_backend import BackendClient
    from tools.lemon_backend.stored_value_sheet import get_worksheet

    keys = {label: key for key, label in get_area_options()}
    if region not in keys:
        raise ValueError(f"鯨躍發票沒有「{region}」的設定")
    label = "修正發票金額" if kind == "correction" else "二聯改三聯"
    action = "cancel" if kind != "correction" and st.session_state.get("change_order_triplicate_action") == "作廢原發票" else "allowance"
    ws = get_worksheet(region)
    values = ws.get_all_values()
    backend = BackendClient(keys[region])
    plans = {}
    for row in rows:
        try:
            item = source_candidate(values[row - 1] if row - 1 < len(values) else [], row, kind)
            if item is None:
                raise ValueError(f"已不是待處理的{label}")
            validate_source(ws, item)
            plans[row] = prepare(keys[region], item, backend, original_action=action)
        except Exception as exc:
            st.warning(f"{region} 第 {row} 列{label}未排入：{exc}")
    return plans


def _sync_now(selected: list[dict], log: Callable[[str], None]) -> None:
    """只需回寫的列直接在雲端回寫（不經本機 Agent）。"""
    rows = batch.selected_rows_by_region(selected)
    with st.spinner("回寫系統中…"):
        results = batch.sync(list(rows), log=log, rows=rows)
    done = sum(len(r["done"]) for r in results.values())
    failed = sum(len(r["failed"]) for r in results.values())
    (st.success if not failed else st.warning)(f"回寫完成 {done} 筆，失敗 {failed} 筆")
    st.session_state.pop(STATE_KEY, None)


def _offer_scheduled_result() -> None:
    """今天有排程盤點結果時，可直接載入接著執行（不用重新盤點）。"""
    try:
        from tools.scheduling import scan_results

        entry = scan_results.latest_today("change_order_scan")
    except Exception:
        return
    if not entry:
        return
    if st.button(f"📋 載入今天 {entry['time'][-5:]} 排程盤點結果（{entry['summary']}）", key="change_order_scan_load_scheduled"):
        st.session_state[STATE_KEY] = scan_results.load_items("change_order_scan")
        st.session_state[f"{STATE_KEY}_from"] = entry["time"]
        scan_results.mark("change_order_scan", scan_results.OPENED)
        st.rerun()
