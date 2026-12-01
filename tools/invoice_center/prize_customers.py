"""Read customer details by exact invoice number; never send LINE messages.

2026-12-02 Jenny：中獎發票先把查得到的欄位填入，不因缺姓名或地址整批失敗；
訂單沒有地址（例如儲值金購買）時，用訂購人手機號碼、再用姓名查其他訂單的服務地址。
仍查不到的只提醒，請人工補。
"""
from __future__ import annotations

from typing import Callable
from urllib.parse import urlparse

from tools.lemon_backend.client import BackendClient
from tools.lemon_backend.orders import (
    _extract_purchase_list_data,
    normalize_phone,
    parse_purchase_list_page,
    purchase_params,
)


def _distinct(values) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def customer_record(html: str, invoice_no: str) -> dict[str, str]:
    """發票號碼完全相符的訂單客戶資料：name／address／link／phone（查不到或不一致的欄位留空）。
    note 說明留空的原因；找不到任何訂單時 note 也會寫明。"""
    matches = [item for item in _extract_purchase_list_data(html)
               if str(item.get("invoice_no") or "").strip().upper() == invoice_no.upper()]
    if not matches:
        return {"name": "", "address": "", "link": "", "phone": "", "note": "後台找不到這張發票的訂單"}
    names, addresses, links, phones = [], [], [], []
    for item in matches:
        member = item.get("member") or {}
        names.append(str(item.get("name") or member.get("name") or "").strip())
        addresses.append(str(item.get("address") or "").strip())
        link = str(member.get("line") or "").strip()
        if link and (urlparse(link).scheme not in {"https", "http", "line"}):
            raise RuntimeError(f"發票 {invoice_no} 的 LINE 欄位不是連結，請人工確認")
        links.append(link)
        phones.append(normalize_phone(str(item.get("phone") or member.get("phone") or member.get("mobile") or "")))
    record, notes = {}, []
    for key, label, values in (("name", "訂購人姓名", names), ("address", "地址", addresses),
                               ("link", "LINE", links), ("phone", "手機", phones)):
        distinct = _distinct(values)
        record[key] = distinct[0] if len(distinct) == 1 else ""
        if len(distinct) > 1 and key in ("name", "address"):
            notes.append(f"{label}有 {len(distinct)} 種（{'／'.join(distinct)}）")
    record["note"] = "；".join(notes)
    return record


def customer_from_html(html: str, invoice_no: str) -> tuple[str, str, str]:
    record = customer_record(html, invoice_no)
    return record["name"], record["address"], record["link"]


def _addresses_from_orders(orders, name: str = "") -> list[str]:
    """訂單清單裡的服務地址（後台依新到舊排列，保留順序）；有給姓名時只看同名訂單。"""
    return _distinct(str(order.address or "").strip() for order in orders
                     if not name or str(order.customer_name or "").strip() == name)


def find_address(client: BackendClient, name: str, phone: str,
                 log: Callable[[str], None] = print) -> tuple[str, str]:
    """用手機、再用姓名查其他訂單的地址；回傳（地址, 查詢方式說明）。多個地址取最新一筆訂單的。"""
    searches = []
    if phone:
        searches.append((f"手機 {phone}", lambda: client.search_orders_by_phone(phone), ""))
    if name:
        searches.append((f"姓名 {name}", lambda: parse_purchase_list_page(
            client.get_purchase_page(purchase_params(name=name)).text, client.session.base_url), name))
    for label, search, same_name in searches:
        try:
            addresses = _addresses_from_orders(search(), same_name)
        except Exception as exc:
            log(f"⚠️ 用{label}查地址失敗：{exc}")
            continue
        if addresses:
            extra = f"（共 {len(addresses)} 個地址，取最新訂單）" if len(addresses) > 1 else ""
            return addresses[0], f"用{label} 查到{extra}"
    return "", ""


def lookup_customers(area: str, invoices: list[str], log: Callable[[str], None] = print,
                     ) -> dict[str, tuple[str, str, str]]:
    client = BackendClient(area)
    result = {}
    incomplete = []
    for invoice in dict.fromkeys(invoices):
        response = client.get_purchase_page(purchase_params(keyword=invoice))
        record = customer_record(response.text, invoice)
        if not record["address"] and (record["phone"] or record["name"]):
            address, how = find_address(client, record["name"], record["phone"], log)
            if address:
                record["address"] = address
                log(f"[{area}] 發票 {invoice} 訂單沒有地址，{how}：{address}")
        missing = [label for key, label in (("name", "訂購人姓名"), ("address", "地址")) if not record[key]]
        if missing:
            reason = f"（{record['note']}）" if record["note"] else ""
            incomplete.append(invoice)
            log(f"⚠️ [{area}] 發票 {invoice} 缺少{'、'.join(missing)}{reason}，已先填入其他欄位，請人工補")
        if record["name"] and not record["link"]:
            log(f"[{area}] 發票 {invoice} 後台未提供 LINE 連結，保留姓名純文字")
        result[invoice] = (record["name"], record["address"], record["link"])
    if incomplete:
        log(f"⚠️ [{area}] 共 {len(incomplete)} 張中獎發票資料不完整：{'、'.join(incomplete)}")
    return result
