from __future__ import annotations

import json
import re
import time
from decimal import Decimal
from typing import Any

import streamlit as st

from tools.lemon_backend import BackendClient
from tools.local_agent_queue import create_task, list_tasks

from .invoice_payload_queue import enqueue_payload
from .pending_charge import DISPLAY_COLUMNS, get_pending_invoice_candidates
from .invoice import build_detaildata
from .models import InvoiceLineItem, round_money
from tools.common.area_defaults import default_areas


DELIVERY_OPTIONS = ["會員載具", "手機載具", "自然人憑證", "紙本", "捐贈"]
BUYER_OPTIONS = ["自然人", "公司"]
INVOICE_SETTINGS_CACHE_TTL_SECONDS = 300


def _invoice_editor_disabled_columns() -> list[str]:
    """Only source columns are read-only; Agent activity must not lock selection."""
    return list(DISPLAY_COLUMNS)


def _invoice_action_label(task_running: bool) -> str:
    return "➕ 加入等待佇列" if task_running else "▶ 執行"


def _records(value: Any) -> list[dict[str, Any]]:
    if hasattr(value, "to_dict"):
        return value.to_dict("records")
    return [dict(row) for row in (value or [])]


def _fare_amount(row: dict[str, Any]) -> int:
    from .fare import fare_amount

    amount = fare_amount(row.get("J 內容"))
    if amount <= 0:
        raise ValueError(f"第 {row.get('列號')} 列車馬費金額無法辨識")
    return amount


def _apply_fare_invoice_payload(payload: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    """車馬費發票沿用待收款開票流程，但金額只取 J 欄車馬費。"""
    amount = _fare_amount(row)
    quantity = amount // 100 if amount % 100 == 0 else 1
    unit_price = 100 if amount % 100 == 0 else amount
    item = InvoiceLineItem(
        goodcode="TRAVEL", goodname="車馬費", unit="人" if amount % 100 == 0 else "式",
        quantity=str(quantity), unitprice=str(unit_price), amount=str(amount),
        fremark=str(row.get("J 內容") or "").strip(),
    )
    result = dict(payload)
    result["detaildata"] = build_detaildata([item])
    if str(result.get("buyer_identifier") or "").strip():
        net = int(round_money(Decimal(amount) / Decimal("1.05")))
        result.update({"saleamount": str(net), "taxamount": str(amount - net), "totalamount": str(amount)})
    else:
        result.update({"saleamount": str(amount), "taxamount": "0", "totalamount": str(amount)})
    note = str(result.get("mainremark") or "").strip()
    result["mainremark"] = f"{note}；車馬費發票" if note else "車馬費發票"
    return result


def _fresh_cached_value(entry: Any, now: float) -> dict[str, str] | None:
    if not isinstance(entry, dict):
        return None
    cached_at = entry.get("cached_at")
    value = entry.get("value")
    if not isinstance(cached_at, (int, float)) or not isinstance(value, dict):
        return None
    if now - cached_at >= INVOICE_SETTINGS_CACHE_TTL_SECONDS:
        return None
    return dict(value)


def install(ui) -> None:
    """Pick invoice rows once, show progress/payload, and dispatch Agent without a second user action."""

    def _backend_client(area_key: str) -> BackendClient:
        clients = st.session_state.setdefault("invoice_pending_backend_clients", {})
        client = clients.get(area_key)
        if client is None:
            client = BackendClient(area_key)
            clients[area_key] = client
        return client

    def _current_invoice_settings(area_key: str, order_no: str) -> dict[str, str]:
        suffix = str(st.session_state.get("invoice_center_order_suffix", "-1") or "-1")
        cache = st.session_state.setdefault("invoice_pending_settings_cache", {})
        cache_key = (area_key, order_no, suffix)
        now = time.monotonic()
        cached = _fresh_cached_value(cache.get(cache_key), now)
        if cached is not None:
            return cached

        _order, payload = ui.fetch_backend_order_invoice_payload(
            area_key,
            order_no,
            suffix=suffix,
            backend_client=_backend_client(area_key),
        )
        buyer_identifier = str(getattr(payload, "buyer_identifier", "") or "").strip()
        buyer_name = str(getattr(payload, "buyer_name", "") or "").strip()
        carrier_type = str(getattr(payload, "carriertype", "") or "").strip()
        carrier_no = str(getattr(payload, "carrierid1", "") or "").strip()
        donate = str(getattr(payload, "donate", "") or "").strip()
        donate_code = str(getattr(payload, "donatevat", "") or "").strip()

        if buyer_identifier:
            delivery, carrier_value, buyer_type = "紙本", "", "公司"
        elif donate == "1" or donate_code:
            delivery, carrier_value, buyer_type = "捐贈", donate_code, "自然人"
        elif carrier_type == "3J0002":
            delivery, carrier_value, buyer_type = "手機載具", carrier_no, "自然人"
        elif carrier_type == "CQ0001":
            delivery, carrier_value, buyer_type = "自然人憑證", carrier_no, "自然人"
        elif carrier_type:
            delivery, carrier_value, buyer_type = "會員載具", carrier_no, "自然人"
        else:
            delivery, carrier_value, buyer_type = "紙本", "", "自然人"

        result = {
            "發票對象": buyer_type,
            "發票方式": delivery,
            "公司抬頭": buyer_name if buyer_type == "公司" else "",
            "統編": buyer_identifier,
            "載具/捐贈碼": carrier_value,
            "API開立類型": "一般發票",
        }
        cache[cache_key] = {"cached_at": now, "value": result}
        return result

    def _apply_override(row: dict[str, Any]) -> None:
        buyer_type = str(row.get("發票對象") or "自然人")
        delivery = str(row.get("發票方式") or "會員載具")
        st.session_state["invoice_center_buyer_type"] = buyer_type
        st.session_state["invoice_center_delivery_method"] = delivery
        st.session_state["invoice_center_invoice_type"] = str(row.get("API開立類型") or "一般發票")
        if buyer_type == "公司":
            company_title = str(row.get("公司抬頭") or "").strip()
            st.session_state["invoice_center_company_title"] = company_title
            st.session_state["invoice_center_buyer_name"] = company_title
            st.session_state["invoice_center_buyer_identifier"] = str(row.get("統編") or "").strip()
        else:
            st.session_state["invoice_center_buyer_identifier"] = ""
            st.session_state["invoice_center_company_title"] = ""

        carrier = str(row.get("載具/捐贈碼") or "").strip()
        for key in (
            "invoice_center_member_carrier",
            "invoice_center_mobile_barcode",
            "invoice_center_citizen_cert",
            "invoice_center_donate_code",
        ):
            st.session_state[key] = ""
        if delivery == "會員載具":
            st.session_state["invoice_center_member_carrier"] = carrier
        elif delivery == "手機載具":
            st.session_state["invoice_center_mobile_barcode"] = carrier
        elif delivery == "自然人憑證":
            st.session_state["invoice_center_citizen_cert"] = carrier
        elif delivery == "捐贈":
            st.session_state["invoice_center_donate_code"] = carrier

    def _build_payload(area_key: str, order_no: str, override: dict[str, Any] | None,
                       source: dict[str, Any]) -> dict[str, Any]:
        suffix = str(st.session_state.get("invoice_center_order_suffix", "-1") or "-1")
        extra_rows: list = []
        if source.get("_invoice_flow") == "merged":
            # 合併開立：先讀其他訂單的品項，最後再讀第一張訂單（發票對象／載具／統編以第一張為準）
            order_nos = list(source.get("_order_nos") or [])
            if len(order_nos) < 2:
                raise ValueError(f"第 {source.get('列號')} 列合併開立發票：G 欄要有兩張以上訂單編號")
            order_no = order_nos[0]
            for other in order_nos[1:]:
                ui._load_backend_order(area_key, other, suffix)
                extra_rows += ui._normalize_line_items(st.session_state.get("invoice_center_line_items", []))
        ui._load_backend_order(area_key, order_no, suffix)
        if override is not None:
            _apply_override(override)
        rows = ui._normalize_line_items(st.session_state.get("invoice_center_line_items", [])) + extra_rows
        totals = ui._calculate_totals(rows)
        payload = ui._build_payload(area_key, order_no, suffix, rows, totals)
        result = ui.create_invoice_from_payload(payload, dry_run=True).payload
        if source.get("_invoice_flow") == "fare":
            result = _apply_fare_invoice_payload(result, source)
        if source.get("_invoice_flow") == "merged":
            note = str(result.get("mainremark") or "").strip()
            merged = "合併開立：" + "、".join(source.get("_order_nos") or [])
            result["mainremark"] = f"{note}；{merged}" if note else merged
        return result

    def _prepare(rows: list[dict[str, Any]], area_key: str) -> list[dict[str, Any]]:
        prepared: list[dict[str, Any]] = []
        for row in rows:
            order_no = str(row.get("G 訂單編號") or row.get("_order_no") or "").strip()
            if not order_no:
                continue
            override = row if bool(row.get("變更發票")) else None
            prepared.append({
                "order_no": order_no,
                "source_row": int(row.get("列號") or 0),
                "payload": _build_payload(area_key, order_no, override, row),
            })
        return prepared

    def _enqueue(prepared: list[dict[str, Any]], area_label: str) -> None:
        if not prepared:
            raise ValueError("沒有可送出的 Payload")
        created_by = st.session_state.get("username", "Tool System")
        for item in prepared:
            enqueue_payload(
                area_label,
                item["order_no"],
                json.dumps(item["payload"], ensure_ascii=False),
                created_by=created_by,
                source_row=item["source_row"],
            )

    def _dispatch(prepared: list[dict[str, Any]], area_label: str) -> dict:
        _enqueue(prepared, area_label)
        created_by = st.session_state.get("username", "Tool System")
        task = create_task(
            "cetustek.login",
            {"area": area_label, "cdp_url": "http://127.0.0.1:9222"},
            created_by=created_by,
        )
        st.session_state["invoice_cetustek_task_id"] = task.get("task_id", "")
        return task

    def prepare_pending_invoices(area_label: str, rows: list[int]) -> None:
        """清潔異動整合執行用：指定列以訂單原發票設定（不變更）組資料並排入 Payload；
        不另排鯨躍任務，由整合執行的 Agent 任務在該區鯨躍步驟開立。"""
        _enqueue(_prepare(_pending_candidates(area_label, rows), _area_key(area_label)), area_label)

    def _area_key(area_label: str) -> str:
        key_by_label = {display: key for key, display in ui.get_area_options()}
        if area_label not in key_by_label:
            raise ValueError(f"鯨躍發票沒有「{area_label}」的設定")
        return key_by_label[area_label]

    def _pending_candidates(area_label: str, rows: list[int]) -> list[dict[str, Any]]:
        wanted = {int(row) for row in rows}
        candidates = [row for row in get_pending_invoice_candidates(area_label) if int(row["列號"]) in wanted]
        missing = wanted - {int(row["列號"]) for row in candidates}
        if missing:
            raise ValueError(f"{area_label} 第 {'、'.join(map(str, sorted(missing)))} 列已不是待開立發票（O 已有發票或狀態已變）")
        return candidates

    def queue_pending_invoices(area_label: str, rows: list[int]) -> dict:
        """指定列以訂單原發票設定（不變更）組資料並排入鯨躍填表。"""
        return _dispatch(_prepare(_pending_candidates(area_label, rows), _area_key(area_label)), area_label)

    def _find_invoice_task(area_label: str) -> dict[str, str] | None:
        task_id = str(st.session_state.get("invoice_cetustek_task_id") or "")
        created_by = str(st.session_state.get("username") or "Tool System")
        tasks = list_tasks(limit=100)
        if task_id:
            match = next((item for item in tasks if item.get("task_id") == task_id), None)
            if match:
                return match
        for item in tasks:
            if item.get("action") != "cetustek.login" or item.get("created_by") != created_by:
                continue
            try:
                params = json.loads(item.get("params_json") or "{}")
            except (TypeError, ValueError):
                params = {}
            if str(params.get("area") or "") == area_label:
                st.session_state["invoice_cetustek_task_id"] = item.get("task_id", "")
                return item
        return None


    def _render_active_payload() -> None:
        prepared = st.session_state.get("invoice_active_payloads") or []
        if not prepared:
            return
        st.info("⏳ 目前正在執行：驗證鯨躍授權 → 直接填入表單 → 等你人工按下一步及儲存 → 回填 O／AA")
        st.markdown("### 🧾 Payload（備用）")
        st.caption(
            "程式會直接填入鯨躍表單，不需要篡改猴；"
            "若需查看備用資料，可按 JSON 程式碼框右上角的複製圖示。"
        )
        for item in prepared:
            with st.expander(f"Payload：{item['order_no']}", expanded=len(prepared) == 1):
                st.code(
                    json.dumps(item["payload"], ensure_ascii=False, indent=2),
                    language="json",
                )

    def render_invoice_create() -> None:
        options = ui.get_area_options()
        labels = [display for _key, display in options]
        key_by_label = {display: key for key, display in options}

        st.markdown("### 📍 執行區域")
        picked = st.multiselect("地區", labels, default=default_areas(labels), label_visibility="collapsed",
                                key="invoice_pending_picker_areas", placeholder="請選擇地區")
        # 每列都要查後台發票設定，預設只帶第一個地區，需要再加選。
        picked = [label for label in labels if label in picked]
        if not picked:
            st.caption("⚠️ 請至少選擇一個地區")
        for area_label in picked:
            if len(picked) > 1:
                st.markdown(f"#### {area_label}")
            _render_area(area_label, key_by_label[area_label])

        _render_active_payload()

    def _render_area(area_label: str, area_key: str) -> None:
        try:
            task_snapshot = _find_invoice_task(area_label)
        except Exception as exc:
            task_snapshot = None
            st.warning(f"讀取執行日誌失敗：{exc}")
        task_running = bool(
            task_snapshot and str(task_snapshot.get("status") or "") in {"pending", "running"}
        )

        try:
            candidates = get_pending_invoice_candidates(area_label)
            select_all = st.checkbox("全選", key=f"invoice_pending_select_all_v2_{area_label}")
            visible_rows = []
            for source in candidates:
                item = {key: source.get(key, "") for key in DISPLAY_COLUMNS}
                order_no = str(source.get("G 訂單編號") or source.get("_order_no") or "").strip()
                current = _current_invoice_settings(area_key, order_no) if order_no else {
                    "發票對象": "自然人",
                    "發票方式": "紙本",
                    "公司抬頭": "",
                    "統編": "",
                    "載具/捐贈碼": "",
                    "API開立類型": "一般發票",
                }
                item.update({"選取": bool(select_all), "變更發票": False, **current})
                visible_rows.append(item)

            editor = st.data_editor(
                visible_rows,
                hide_index=True,
                use_container_width=True,
                disabled=_invoice_editor_disabled_columns(),
                column_order=["選取", *DISPLAY_COLUMNS, "變更發票", "發票對象", "發票方式", "公司抬頭", "統編", "載具/捐贈碼", "API開立類型"],
                column_config={
                    "選取": st.column_config.CheckboxColumn("執行", default=False),
                    "變更發票": st.column_config.CheckboxColumn("變更發票", help="不勾選＝完全沿用訂單原發票設定"),
                    "發票對象": st.column_config.SelectboxColumn("發票對象", options=BUYER_OPTIONS),
                    "發票方式": st.column_config.SelectboxColumn("發票方式", options=DELIVERY_OPTIONS),
                    "公司抬頭": st.column_config.TextColumn("公司抬頭"),
                    "統編": st.column_config.TextColumn("統編"),
                    "載具/捐贈碼": st.column_config.TextColumn("載具/捐贈碼"),
                    "API開立類型": st.column_config.SelectboxColumn("API開立類型", options=list(ui.INVOICE_TYPE_OPTIONS.keys())),
                },
                key=f"invoice_pending_picker_v2_{area_label}_{int(select_all)}",
            )
            edited_rows = _records(editor)
            selected = [row for row in edited_rows if row.get("選取")]
            by_row = {row["列號"]: row for row in candidates}
            queue: list[dict[str, Any]] = []
            for row in selected:
                source = by_row.get(row.get("列號"))
                if source:
                    merged = dict(source)
                    merged.update(row)
                    queue.append(merged)
            st.caption(f"待開立發票：{len(candidates)} 筆；已勾選：{len(queue)} 筆")
            st.caption("發票欄位顯示訂單目前設定；需要改紙本／載具／統編等才勾『變更發票』。")
        except Exception as exc:
            queue = []
            st.error(f"讀取清潔異動表失敗：{exc}")

        invalid = [
            str(row.get("G 訂單編號") or "")
            for row in queue
            if row.get("變更發票")
            and row.get("發票對象") == "公司"
            and not str(row.get("統編") or "").strip()
        ]
        if invalid:
            st.warning("公司發票尚缺統編：" + "、".join(invalid))

        if st.button(
            _invoice_action_label(task_running),
            type="primary",
            use_container_width=True,
            disabled=not queue or bool(invalid),
            key=f"invoice_pending_run_{area_label}",
        ):
            try:
                prepared = _prepare(queue, area_key)
                st.session_state["invoice_active_payloads"] = prepared
                st.session_state["invoice_active_area"] = area_label
                st.session_state["invoice_agent_dispatched"] = True
                _dispatch(prepared, area_label)
                st.rerun()
            except Exception as exc:
                st.session_state.pop("invoice_active_payloads", None)
                st.session_state.pop("invoice_active_area", None)
                st.error(f"發票流程啟動失敗：{exc}")

    ui.render_invoice_create = render_invoice_create
    ui.queue_pending_invoices = queue_pending_invoices
    ui.prepare_pending_invoices = prepare_pending_invoices
