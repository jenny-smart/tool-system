"""台北固定費用請款：依月份抓信、計算金額並寫入請款記錄。"""
from __future__ import annotations

import argparse
import email
import email.utils
import imaplib
import io
import os
import re
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from email.header import decode_header
from typing import Any

from tools.bank_statement.internal_payment_registry import PAYMENT_REQUEST_TYPE, resolve_report_location
from tools.common.config_loader import get_sheets_service
from tools.finance_management.execution_log import log_execution
from tools.finance_management.taipei_fixed_expense_invoice_helpers import (
    parse_zhongdian_invoice_total,
    sum_tradevan_invoices,
)

TW_TZ = timezone(timedelta(hours=8))
AREA = "台北"
TOOL_NAME = "台北固定費用請款"
REQUEST_SHEET_RANGE = "A:I"

AWS_SUBJECT = "Amazon Web Services Tax Invoice Available"
ZHENDAN_SUBJECT = "震旦集團電子發票加值中心通知信"
ZHONGDIAN_SUBJECT = "各分店每月發票金額確認"
TRADEVAN_SUBJECT = "台灣連線股份有限公司電子發票開立通知"

AWS_CHARGE_RE = re.compile(r"AWS Service Charges\s*USD\s*([\d,]+\.\d{2})", re.I)
FX_RATE_RE = re.compile(r"1\s*USD\s*=\s*([\d.]+)\s*TWD", re.I)
ZHENDAN_TOTAL_RE = re.compile(r"總計\s+([\d,]+)")
# 每月固定：(費用說明, 請款類別, 金額, 收款對象)；每月 1 日由【整合執行】固定費用自動新增當月
OFFICE_RENT_ITEMS = [
    ("辦公室租金", "辦公室租金", 77343, "信義路四段房東韓承艗"),
    ("辦公室管理費", "辦公室租金", 9392, "辦公室管理費新"),
]
_IMAP_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _get_secret(key: str) -> str:
    value = os.environ.get(key, "").strip()
    if value:
        return value
    try:
        import streamlit as st
        return str(st.secrets.get(key, "") or "").strip()
    except Exception:
        return ""


def _imap_connect() -> tuple[imaplib.IMAP4_SSL, str]:
    user = _get_secret("TAIPEI_FIXED_EXPENSE_GMAIL_USER") or _get_secret("GMAIL_401_USER") or _get_secret("GMAIL_USER")
    password = _get_secret("TAIPEI_FIXED_EXPENSE_GMAIL_APP_PASSWORD") or _get_secret("GMAIL_401_APP_PASSWORD") or _get_secret("GMAIL_APP_PASSWORD")
    if not user or not password:
        raise EnvironmentError("需要台北固定費用 Gmail 帳號/App Password（可沿用 GMAIL_401 設定）")
    imap = imaplib.IMAP4_SSL("imap.gmail.com")
    imap.login(user, password)
    return imap, user


def _imap_date(dt: datetime) -> str:
    return f"{dt.day:02d}-{_IMAP_MONTHS[dt.month - 1]}-{dt.year:04d}"


def _search_by_subject(imap, subject: str, since: str, before: str) -> list[bytes]:
    imap.literal = subject.encode("utf-8")
    typ, data = imap.search("UTF-8", "SINCE", since, "BEFORE", before, "SUBJECT")
    if typ != "OK":
        raise RuntimeError(f"IMAP 搜尋失敗：{subject}")
    return data[0].split() if data and data[0] else []


def _fetch_message(imap, num: bytes):
    typ, data = imap.fetch(num, "(RFC822)")
    if typ != "OK" or not data or not data[0]:
        return None
    return email.message_from_bytes(data[0][1])


def _message_datetime(msg) -> datetime:
    parsed = email.utils.parsedate_tz(msg.get("Date", "") or "")
    return datetime.fromtimestamp(email.utils.mktime_tz(parsed), TW_TZ) if parsed else datetime.now(TW_TZ)


def _matching_messages(imap, subject: str, since: str, before: str):
    messages = [_fetch_message(imap, n) for n in _search_by_subject(imap, subject, since, before)]
    messages = [m for m in messages if m is not None]
    if not messages:
        raise RuntimeError(f"找不到符合條件的信件：{subject}")
    return sorted(messages, key=_message_datetime, reverse=True)


def _plain_body(msg) -> str:
    plain = html_body = ""
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        if "attachment" in str(part.get("Content-Disposition", "")):
            continue
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        if part.get_content_type() == "text/plain" and not plain:
            plain = text
        elif part.get_content_type() == "text/html" and not html_body:
            html_body = text
    if plain.strip():
        return plain
    import html as html_module
    text = re.sub(r"</p>|</div>|</tr>|</li>|</td>|</th>|<br\s*/?>", "\n", html_body, flags=re.I)
    return html_module.unescape(re.sub(r"<[^>]+>", "", text))


def _decode_filename(part) -> str:
    raw = part.get_filename()
    if not raw:
        return ""
    return "".join(c.decode(cs or "utf-8", errors="replace") if isinstance(c, bytes) else c for c, cs in decode_header(raw))


def _pdf_texts(msg) -> list[str]:
    import pdfplumber
    result = []
    for part in msg.walk():
        if not _decode_filename(part).lower().endswith(".pdf"):
            continue
        data = part.get_payload(decode=True)
        if data:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                result.append("\n".join(page.extract_text() or "" for page in pdf.pages))
    return result


def _parse_decimal(text: str) -> Decimal:
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError(f"無法解析金額：{text}") from exc


def _round_twd(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_aws_invoice(text: str) -> tuple[int, str]:
    charge, rate = AWS_CHARGE_RE.search(text), FX_RATE_RE.search(text)
    if not charge or not rate:
        raise ValueError("AWS PDF 找不到服務費或台幣匯率")
    usd, fx = _parse_decimal(charge.group(1)), _parse_decimal(rate.group(1))
    amount = _round_twd(usd * fx * Decimal("1.015"))
    return amount, f"TWD rate={fx}，USD{usd} × rate × 1.015={amount}"


def parse_zhendan_invoice(text: str) -> tuple[int, str]:
    match = ZHENDAN_TOTAL_RE.search(text)
    if not match:
        raise ValueError("震旦行 PDF 找不到總計金額")
    return int(match.group(1).replace(",", "")), ""


def _parse_single_message(label: str, msg, parser):
    if label == "眾點":
        return parser(_plain_body(msg))
    last = None
    for text in _pdf_texts(msg):
        try:
            return parser(text)
        except Exception as exc:
            last = exc
    raise last or RuntimeError("信件沒有可解析的 PDF 附件")


def _period_window(period: str) -> tuple[datetime, datetime]:
    year, month = int(period[:4]), int(period[4:6])
    start = datetime(year, month, 1, tzinfo=TW_TZ)
    end = datetime(year + (month == 12), 1 if month == 12 else month + 1, 1, tzinfo=TW_TZ)
    return start, end


def _next_period(period: str) -> str:
    year, month = int(period[:4]), int(period[4:6])
    year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return f"{year:04d}{month:02d}"


def _existing_memos(service, spreadsheet_id: str, sheet_title: str) -> set[str]:
    result = service.spreadsheets().values().get(spreadsheetId=spreadsheet_id, range=f"'{sheet_title}'!E:E").execute()
    return {str(r[0]).strip() for r in result.get("values", []) if r and str(r[0]).strip()}


def _already_submitted(existing: set[str], memo: str) -> bool:
    return any(x == memo or x.startswith(memo + "，") for x in existing)


LEGACY_TRADEVAN_LAST_PERIOD = "202610"
# 2026-12-02 Jenny：台灣連線跟震旦行／Amazon 一樣記期別月份（例 12/1 期別 202611 記 2026.11-台灣連線）。
# 202611 是改回來的第一期：11/1 舊規則（記隔月）已寫過一筆「2026.11-台灣連線」（那是 10 月期別的），
# 所以這期只認 12 月以後新增的「2026.11-台灣連線」或舊規則的「2026.12-台灣連線」為已新增。
TRADEVAN_SWITCH_PERIOD = "202611"


def _tradevan_submitted(service, spreadsheet_id: str, sheet_title: str, existing: set[str], period: str,
                        period_label: str, next_label: str) -> bool:
    label = "台灣連線"
    if period < TRADEVAN_SWITCH_PERIOD:  # 舊規則：記隔月（202610 以前另認期別月份）
        return _already_submitted(existing, f"{next_label}-{label}") or (
            period <= LEGACY_TRADEVAN_LAST_PERIOD and _already_submitted(existing, f"{period_label}-{label}"))
    if period > TRADEVAN_SWITCH_PERIOD:
        return _already_submitted(existing, f"{period_label}-{label}")
    if _already_submitted(existing, f"{next_label}-{label}"):  # 12/1 舊規則已記成 2026.12
        return True
    result = service.spreadsheets().values().get(spreadsheetId=spreadsheet_id, range=f"'{sheet_title}'!C:E").execute()
    switch_start = f"{_next_period(period)[:4]}/{_next_period(period)[4:]}"
    for row in result.get("values", []):
        when = str(row[0]).strip().replace("-", "/") if row else ""
        memo = str(row[2]).strip() if len(row) > 2 else ""
        if _already_submitted({memo}, f"{period_label}-{label}") and when[:7] >= switch_start:
            return True
    return False
MAIL_ITEMS = ("Amazon Web Services", "震旦行", "眾點", "台灣連線")
RENT_LABELS = tuple(label for label, *_rest in OFFICE_RENT_ITEMS)


def submit_taipei_fixed_expenses(period: str, run_type: str = "手動", only: set[str] | None = None) -> dict[str, Any]:
    """period＝費用期別（上個月）；查 period 隔月收到的信。
    辦公室租金、辦公室管理費是預付當月（2026-11 Jenny）：費用說明記隔月（＝執行的月份），
    例如期別 202611（12/1 執行）記成 2026.12-辦公室租金；
    台灣連線、震旦行、Amazon、行銷費用（眾點）記期別月份 2026.11（2026-12-02 Jenny：台灣連線改記期別月份）。
    only：只處理這些項目（MAIL_ITEMS／RENT_LABELS 的名稱），None＝全部。"""
    period = (period or "").strip()
    if not re.fullmatch(r"\d{6}", period):
        raise ValueError("請輸入 6 位數期別（YYYYMM），例如 202608")
    period_label = f"{period[:4]}.{period[4:6]}"
    mail_label = period_label
    next_label = f"{_next_period(period)[:4]}.{_next_period(period)[4:6]}"
    wanted = (lambda name: only is None or name in only)
    invoice_start, invoice_end = _period_window(_next_period(period))
    invoice_since, invoice_before = _imap_date(invoice_start), _imap_date(invoice_end)
    now = datetime.now(TW_TZ).strftime("%Y/%m/%d %H:%M:%S")
    spreadsheet_id, sheet_title = resolve_report_location(PAYMENT_REQUEST_TYPE, AREA)
    service = get_sheets_service()
    existing = _existing_memos(service, spreadsheet_id, sheet_title)
    rows: list[list[Any]] = []
    items: list[dict[str, Any]] = []
    errors: list[str] = []
    mailbox_user = ""

    def append_row(label: str, category: str, payee: str, amount: int, detail: str = "", memo_label: str | None = None):
        base = f"{mail_label}-{memo_label or label}"
        memo = base + (f"，{detail}" if detail else "")
        rows.append(["待付款", "", now, category, memo, amount, "", payee, ""])
        items.append({"label": label, "amount": amount, "matched": None, "status": "成功"})

    expected_mail_memos = [memo for name, memo in (
        ("Amazon Web Services", f"{mail_label}-Amazon Web Services"),
        ("震旦行", f"{period_label}-震旦行"),
        ("眾點", f"{period_label}-眾點"),
    ) if wanted(name)]
    needs_mail = any(not _already_submitted(existing, memo) for memo in expected_mail_memos) or (
        wanted("台灣連線") and not _tradevan_submitted(service, spreadsheet_id, sheet_title, existing, period,
                                                     period_label, next_label))
    if needs_mail:
        try:
            imap, mailbox_user = _imap_connect()
            imap.select("INBOX")
            try:
                singles = [
                    ("Amazon Web Services", AWS_SUBJECT, "其他行銷", "台新信用卡妃公用", parse_aws_invoice, mail_label, invoice_since, invoice_before),
                    ("震旦行", ZHENDAN_SUBJECT, "其他租金", "震旦行", parse_zhendan_invoice, period_label, invoice_since, invoice_before),
                    ("眾點", ZHONGDIAN_SUBJECT, "行銷費用", "眾點", parse_zhongdian_invoice_total, period_label, invoice_since, invoice_before),
                ]
                for label, subject, category, payee, parser, memo_period, search_since, search_before in singles:
                    if not wanted(label):
                        continue
                    base = f"{memo_period}-{label}"
                    if _already_submitted(existing, base):
                        items.append({"label": label, "amount": None, "matched": None, "status": "略過（本期已新增過）"})
                        continue
                    try:
                        messages = _matching_messages(imap, subject, search_since, search_before)
                        result = None
                        last = None
                        for msg in messages:
                            try:
                                result = _parse_single_message(label, msg, parser)
                                break
                            except Exception as exc:
                                last = exc
                        if result is None:
                            raise last or RuntimeError("找到的信件都解析失敗")
                        memo = base + (f"，{result[1]}" if result[1] else "")
                        rows.append(["待付款", "", now, category, memo, result[0], "", payee, ""])
                        items.append({"label": label, "amount": result[0], "matched": len(messages), "status": "成功"})
                    except Exception as exc:
                        errors.append(f"{label}：{exc}")
                        items.append({"label": label, "amount": None, "matched": 0, "status": f"失敗：{exc}"})

                label = "台灣連線"
                if not wanted(label):
                    pass
                elif _tradevan_submitted(service, spreadsheet_id, sheet_title, existing, period, period_label, next_label):
                    items.append({"label": label, "amount": None, "matched": None, "status": "略過（本期已新增過）"})
                else:
                    try:
                        messages = _matching_messages(imap, TRADEVAN_SUBJECT, invoice_since, invoice_before)
                        amount, detail = sum_tradevan_invoices(messages)
                        tradevan_label = next_label if period < TRADEVAN_SWITCH_PERIOD else period_label
                        rows.append(["待付款", "", now, "行銷費用", f"{tradevan_label}-{label}" + (f"，{detail}" if detail else ""),
                                     amount, "", "Jenny", ""])
                        items.append({"label": label, "amount": amount, "matched": None, "status": "成功"})
                        items[-1]["matched"] = len(messages)
                    except Exception as exc:
                        errors.append(f"{label}：{exc}")
                        items.append({"label": label, "amount": None, "matched": 0, "status": f"失敗：{exc}"})

            finally:
                try:
                    imap.logout()
                except Exception:
                    pass
        except Exception as exc:
            errors.append(f"Gmail：{exc}")
            items.append({"label": "Gmail", "amount": None, "matched": 0, "status": f"失敗：{exc}"})

    # 2026-11-05 Jenny：辦公室租金／管理費跟台灣連線一樣付當月，記隔月（＝執行的月份），
    # 例如 11/1 執行（期別 202610）記 2026.11-辦公室租金；行銷費用（眾點）、Amazon 記前一月 2026.10。
    for label, category, amount, payee in OFFICE_RENT_ITEMS:
        if not wanted(label):
            continue
        base = f"{next_label}-{label}"
        if _already_submitted(existing, base):
            items.append({"label": label, "amount": None, "matched": None, "status": "略過（本期已新增過）"})
        else:
            rows.append(["待付款", "", now, category, base, amount, "", payee, ""])
            items.append({"label": label, "amount": amount, "matched": None, "status": "成功"})

    if rows:
        service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id,
            range=f"'{sheet_title}'!{REQUEST_SHEET_RANGE}",
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body={"values": rows},
        ).execute()
    status = "成功" if not errors else "部分失敗"
    item_lines = "\n".join(f"{i['label']}：{i['status']}" + (f"（{i['amount']}）" if i['amount'] is not None else "") for i in items)
    log_execution(TOOL_NAME, AREA, status, f"{run_type}｜信箱={mailbox_user}｜執行期別={period_label}｜發票內容期別={mail_label}｜新增 {len(rows)} 筆\n{item_lines}")
    return {"period": period, "period_label": period_label, "mail_period_label": mail_label, "sheet_title": sheet_title, "rows_added": len(rows), "items": items, "errors": errors, "mailbox": mailbox_user}


MONTH_START_MAIL_ITEMS = ("眾點", "震旦行", "Amazon Web Services")  # 台灣連線在月度盤點（2026-12-02）


def mail_status(period: str, labels=MONTH_START_MAIL_ITEMS) -> dict[str, bool]:
    """請款記錄／台北是否已有期別月份的查信項目（月初盤點用；台灣連線依 TRADEVAN_SWITCH_PERIOD 規則）。"""
    period_label = f"{period[:4]}.{period[4:6]}"
    nxt = _next_period(period)
    next_label = f"{nxt[:4]}.{nxt[4:6]}"
    spreadsheet_id, sheet_title = resolve_report_location(PAYMENT_REQUEST_TYPE, AREA)
    service = get_sheets_service()
    existing = _existing_memos(service, spreadsheet_id, sheet_title)
    result = {}
    for label in labels:
        if label == "台灣連線":
            result[label] = _tradevan_submitted(service, spreadsheet_id, sheet_title, existing, period,
                                                period_label, next_label)
        else:
            result[label] = _already_submitted(existing, f"{period_label}-{label}")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="新增『台北固定費用請款』")
    parser.add_argument("--period", required=True)
    parser.add_argument("--run-type", default="手動")
    args = parser.parse_args()
    print(submit_taipei_fixed_expenses(args.period, args.run_type))


if __name__ == "__main__":
    main()
