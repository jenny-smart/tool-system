"""
內勤薪資單寄信（Gmail）

做法同 salary-system 的承攬費通知信（modules/service_fee_sender.py）：用寄件信箱本人的
Gmail OAuth token 直接寄信，並把發送狀態寫回試算表。取代原本在名冊上用的 mail merge 外掛
（舊分頁 F 欄的「Merge status」）。

資料來源：根目錄》YYYY薪資》YYYY內勤薪資名冊》當月 YYYYMM 分頁（由「內勤薪資單通知信」建立）
  A mail｜B name｜C link｜D 地區｜E memo（＝信件主旨，例如 202611檸檬家事服務_台北薪資單_賴彥妃）
  F 發送時間｜G 狀態｜H 狀態時間｜I Gmail threadId   ← 本程式寫入

規則（與 salary-system 相同）：
- F 欄（發送時間）有值的列不重寄；寄之前也會查寄件備份，有同收件人＋同主旨的信只補記錄不重寄。
- 寄任何一封之前先核對每一列：Email、主旨、連結都要有，而且主旨／連結檔名都是 B 欄這個人、
  是本月、是 D 欄這個地區；任何一列不符就整批不寄。
- 單封寄送失敗寫「失敗：原因」且 F 留空，下次執行會重寄。

測試（test_to 有值）：與正式寄信走同一個 send_payslip_mails()——同樣讀名冊、同樣整批核對、
同樣用 build_body() / build_message() 產生信件，唯一差別是：
  收件人換成 test_to、主旨前加【測試】、只寄第一封待寄的信、不寫回試算表、不查寄件備份。
"""

from __future__ import annotations

import base64
import html
import json
import re
import time
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr
from typing import Callable, Dict, List, Optional

from zoneinfo import ZoneInfo

from . import roster_sheet_name, yyyymm_to_year

TAIPEI_TZ = ZoneInfo("Asia/Taipei")

# 寄件信箱（名冊試算表擁有者）；可用 secrets STAFF_PAYROLL_GMAIL_MAILBOX 覆蓋
DEFAULT_MAILBOX = "salary.lemon@gmail.com"
SENDER_NAME = "檸檬家事服務財務"
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
]

STATUS_COL = "F"
STATUS_HEADERS = ["發送時間", "狀態", "狀態時間", "Gmail threadId"]
LAST_COL = "I"
SENT = "已寄出"
TEST_PREFIX = "【測試】"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAIL_STYLE = "font-size:12pt"
FLUSH_EVERY = 10


def _emit(log, message: str) -> None:
    if callable(log):
        log(message)


def _now_text() -> str:
    return datetime.now(TAIPEI_TZ).strftime("%Y/%m/%d %H:%M:%S")


def _ms_text(ms) -> str:
    return datetime.fromtimestamp(int(ms) / 1000, TAIPEI_TZ).strftime("%Y/%m/%d %H:%M:%S")


def _cell(row: list, idx: int) -> str:
    return str(row[idx]).strip() if idx < len(row) and row[idx] is not None else ""


# ──────────────────────────────────────────────────────────────
# 讀名冊當月分頁
# ──────────────────────────────────────────────────────────────

def read_rows(ws) -> List[dict]:
    values = ws.get(f"A2:{LAST_COL}", value_render_option="FORMATTED_VALUE") or []
    rows = []
    for i, r in enumerate(values, start=2):
        name = _cell(r, 1)
        if not name:  # B 欄姓名空白（例如公式拉下來的空列）略過
            continue
        rows.append({
            "row": i, "email": _cell(r, 0), "name": name, "link": _cell(r, 2),
            "area": _cell(r, 3), "subject": _cell(r, 4),
            "sent_at": _cell(r, 5), "status": _cell(r, 6), "status_at": _cell(r, 7), "thread_id": _cell(r, 8),
        })
    return rows


class _StatusWriter:
    """累積 F:I 的更新，每 FLUSH_EVERY 列寫一次（中斷也不會漏記太多，又不超過 Sheets 配額）。"""

    def __init__(self, ws):
        self.ws, self.pending = ws, []

    def set(self, row: int, sent_at: str, status: str, status_at: str, thread_id: str):
        self.pending.append({"range": f"{STATUS_COL}{row}:{LAST_COL}{row}",
                             "values": [[sent_at, status, status_at, thread_id]]})
        if len(self.pending) >= FLUSH_EVERY:
            self.flush()

    def flush(self):
        if self.pending:
            self.ws.batch_update(self.pending, value_input_option="RAW")
            self.pending = []


# ──────────────────────────────────────────────────────────────
# 寄前核對
# ──────────────────────────────────────────────────────────────

_DRIVE_ID_RE = re.compile(r"(?:/d/|[?&]id=)([A-Za-z0-9_-]{10,})")


def drive_file_id(link: str) -> str:
    m = _DRIVE_ID_RE.search(str(link or ""))
    return m.group(1) if m else ""


def _strip_pdf(name: str) -> str:
    return re.sub(r"(?i)\.pdf$", "", str(name or "").strip())


def check_row(r: dict, yyyymm: str, link_file_name: Optional[Callable[[str], str]] = None) -> str:
    """回傳問題說明；空字串表示這列可以寄（主旨、連結檔案都是 B 欄這個人、本月、D 欄地區）。"""
    name, area, subject = r["name"], r["area"], r["subject"]
    if not EMAIL_RE.match(r["email"]):
        return "無 Email" if not r["email"] else f"Email 格式錯誤（{r['email']}）"
    if not subject:
        return "無主旨"
    if not r["link"]:
        return "無連結"
    if not subject.endswith(f"_{name}"):
        return f"主旨不是{name}（{subject}）"
    if not subject.startswith(yyyymm):
        return f"主旨不是本月（{subject}）"
    if area and f"{area}薪資單" not in subject:
        return f"主旨不是{area}（{subject}）"
    if link_file_name is not None:
        try:
            actual = _strip_pdf(link_file_name(r["link"]))
        except Exception as exc:
            return f"無法讀取連結檔名：{exc}"
        # 內勤PDF產出的檔名：YYYYMM地區薪資單_姓名.pdf
        expected = f"{yyyymm}{area}薪資單_{name}"
        if actual != expected:
            return f"連結檔案不是{expected}（{actual}）"
    return ""


# ──────────────────────────────────────────────────────────────
# 信件內容
# ──────────────────────────────────────────────────────────────

def build_body(r: dict, yyyymm: str) -> str:
    e = html.escape
    link = e(r["link"], quote=True)
    lines = [
        f"{e(r['name'])}&nbsp;&nbsp;&nbsp;您好！",
        "<br>",
        f"這是您 {yyyymm[:4]}年{int(yyyymm[4:])}月 的薪資單，請點以下連結查看：",
        f'<a href="{link}">{e(r["subject"])}</a>',
        "<br>",
        "如有任何問題，請直接回覆這封信告知，謝謝您，辛苦了！",
        "<br>",
        "檸檬家事服務 財務",
    ]
    return f'<div dir="ltr" style="{MAIL_STYLE}">' + "".join(
        x if x == "<br>" else f"<div>{x}</div>" for x in lines) + "</div>"


def _html_to_text(body: str) -> str:
    text = re.sub(r"<br\s*/?>|</div>", "\n", body)
    text = re.sub(r'<a href="([^"]*)">([^<]*)</a>', lambda m: f"{m.group(2)}：{html.unescape(m.group(1))}", text)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def build_message(mailbox: str, sender_name: str, to: str, subject: str, body_html: str) -> dict:
    msg = EmailMessage()
    msg["From"] = formataddr((sender_name, mailbox))
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(_html_to_text(body_html), charset="utf-8")
    msg.add_alternative(
        '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body>' + body_html + "</body></html>",
        subtype="html", charset="utf-8")
    return {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}


# ──────────────────────────────────────────────────────────────
# Gmail
# ──────────────────────────────────────────────────────────────

def _header(msg: dict, name: str) -> str:
    for h in msg.get("payload", {}).get("headers", []):
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def find_already_sent(gmail, to: str, subject: str) -> Optional[dict]:
    """寄件備份裡已有同收件人＋同主旨的信，回傳該信（避免中斷後重跑重複寄）。"""
    q = f'in:sent to:{to} subject:"{subject}"'
    found = gmail.users().messages().list(userId="me", q=q, maxResults=5).execute().get("messages", [])
    for item in found:
        msg = gmail.users().messages().get(userId="me", id=item["id"], format="metadata",
                                           metadataHeaders=["Subject"]).execute()
        if _header(msg, "Subject").strip() == subject:
            return msg
    return None


def send_payslip_mails(
    gmail,
    ws,
    yyyymm: str,
    mailbox: str,
    sender_name: str = SENDER_NAME,
    areas: Optional[List[str]] = None,
    link_file_name: Optional[Callable[[str], str]] = None,
    log: Optional[Callable[[str], None]] = None,
    test_to: str = "",
    pause: float = 0.3,
) -> dict:
    """寄出名冊當月分頁發送時間空白的列（areas 有值時只寄 D 欄是這些地區的列）。
    test_to 有值＝測試：同一套核對與信件內容，只寄第一封到 test_to、主旨加【測試】、不寫回。"""
    testing = bool(str(test_to or "").strip())
    rows = read_rows(ws)
    if areas:
        rows = [r for r in rows if r["area"] in areas]
    todo = [r for r in rows if not r["sent_at"]]
    result = {"sent": 0, "skipped": len(rows) - len(todo), "failed": [], "total": len(rows),
              "test": testing, "test_name": ""}

    if not rows:
        raise RuntimeError(f"「{ws.title}」分頁沒有可寄送的資料（請先執行「內勤薪資單通知信」）")
    if result["skipped"]:
        _emit(log, f"已寄出過 {result['skipped']} 封，不重寄")
    if not todo:
        _emit(log, "✅ 全部都已寄出，沒有待寄的信")
        return result

    # ── 寄前核對：任何一列不符，整批不寄（測試也一樣，才能先發現問題） ──
    writer = None if testing else _StatusWriter(ws)
    mismatched = []
    for r in todo:
        problem = check_row(r, yyyymm, link_file_name)
        if problem:
            mismatched.append(f"{r['name']}（{problem}）")
            if writer:
                writer.set(r["row"], "", f"失敗：{problem}", _now_text(), "")
    if mismatched:
        if writer:
            writer.flush()
        for item in mismatched:
            _emit(log, f"❌ 核對不符：{item}")
        raise RuntimeError(f"{len(mismatched)} 列核對不符，整批未寄出，請修正後重新執行")
    _emit(log, f"核對完成：{len(todo)} 封的 Email、主旨與連結檔案都是同一人")

    if testing:
        targets = todo[:1]
    else:
        ws.update(range_name=f"{STATUS_COL}1:{LAST_COL}1", values=[STATUS_HEADERS], value_input_option="RAW")
        targets = todo

    try:
        for r in targets:
            to = test_to.strip() if testing else r["email"]
            subject = (TEST_PREFIX if testing else "") + r["subject"]
            try:
                if not testing:
                    existing = find_already_sent(gmail, to, subject)
                    if existing:
                        t = _ms_text(existing["internalDate"])
                        writer.set(r["row"], t, SENT, t, existing.get("threadId", ""))
                        _emit(log, f"⚠️ {r['name']} 先前已寄出（{t}），只補記錄不重寄")
                        result["skipped"] += 1
                        continue
                sent = gmail.users().messages().send(userId="me", body=build_message(
                    mailbox, sender_name, to, subject, build_body(r, yyyymm))).execute()
                result["sent"] += 1
                if testing:
                    result["test_name"] = r["name"]
                    _emit(log, f"✅ 測試信已寄到 {to}（內容為 {r['name']} 的正式信；差別只有收件人、主旨加"
                               f"{TEST_PREFIX}、不寫回名冊）")
                else:
                    t = _now_text()
                    writer.set(r["row"], t, SENT, t, sent.get("threadId", ""))
                    _emit(log, f"📧 已寄出：{r['name']} → {to}")
                if pause:
                    time.sleep(pause)
            except Exception as exc:
                if testing:
                    raise
                writer.set(r["row"], "", f"失敗：{str(exc)[:200]}", _now_text(), "")
                result["failed"].append(f"{r['name']}（{exc}）")
    finally:
        if writer:
            writer.flush()

    if not testing:
        _emit(log, f"{'✅' if not result['failed'] else '⚠️'} 內勤薪資單寄信：寄出 {result['sent']} 封，"
                   f"略過 {result['skipped']} 封，失敗 {len(result['failed'])} 封")
        for item in result["failed"]:
            _emit(log, f"❌ 寄送失敗：{item}")
    return result


# ──────────────────────────────────────────────────────────────
# Gmail 授權（同 salary-system：REGION_GMAIL_TOKENS = {"寄件信箱": authorized-user token JSON}）
# ──────────────────────────────────────────────────────────────

def sender_mailbox() -> str:
    from tools.common.google_auth import _oauth_value

    return (_oauth_value("STAFF_PAYROLL_GMAIL_MAILBOX") or DEFAULT_MAILBOX).strip()


def _secret_table(name: str) -> Dict[str, dict]:
    """Streamlit secrets 寫成 TOML 表格（[REGION_GMAIL_TOKENS] 或 inline table）時，st.secrets 回傳的是 dict。"""
    try:
        import streamlit as st

        value = st.secrets.get(name)
    except Exception:
        return {}
    if value and not isinstance(value, str) and hasattr(value, "items"):
        return {str(k): (dict(v) if hasattr(v, "items") else v) for k, v in value.items()}
    return {}


def _load_gmail_tokens() -> Dict[str, dict]:
    from tools.common.google_auth import _oauth_value

    for name in ("STAFF_PAYROLL_GMAIL_TOKENS", "REGION_GMAIL_TOKENS"):
        table = _secret_table(name)
        if table:
            return table
    raw = _oauth_value("STAFF_PAYROLL_GMAIL_TOKENS") or _oauth_value("REGION_GMAIL_TOKENS")
    if not raw:
        raise RuntimeError("tool-system 的 Streamlit secrets 沒有 REGION_GMAIL_TOKENS（Gmail 寄件授權）。"
                           "請先授權寄件信箱，把印出的 JSON 加到「tool-system」這個 app 的 secrets"
                           "（salary-system 的 secrets 是另一份，不會共用），存檔後重新整理再試。")
    try:
        tokens = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"REGION_GMAIL_TOKENS 不是有效的 JSON：{exc}") from exc
    if not isinstance(tokens, dict):
        raise RuntimeError("REGION_GMAIL_TOKENS 必須是 JSON object")
    return tokens


def get_gmail_service(mailbox: str):
    """用寄件信箱本人的 OAuth token 建 Gmail service，並確認 token 真的屬於該信箱。"""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    tokens = {str(k).strip().lower(): v for k, v in _load_gmail_tokens().items()}
    info = tokens.get(mailbox.strip().lower())
    if isinstance(info, str):
        info = json.loads(info)
    if not info:
        raise RuntimeError(f"REGION_GMAIL_TOKENS 沒有 {mailbox} 的授權，請先用 scripts/get_gmail_token.py 授權")
    creds = Credentials.from_authorized_user_info(info, scopes=GMAIL_SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
        except Exception as exc:
            raise RuntimeError(f"{mailbox} 的 Gmail 授權已失效，請重新執行 scripts/get_gmail_token.py：{exc}") from exc
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    actual = str(service.users().getProfile(userId="me").execute().get("emailAddress", "")).strip().lower()
    if actual != mailbox.strip().lower():
        raise RuntimeError(f"授權帳號對不上：「{mailbox}」的授權實際是 {actual or '未知帳號'}，已停止寄信。"
                           f"請在瀏覽器登入 {mailbox} 後重新執行 scripts/get_gmail_token.py，並更新 Secrets。")
    return service


# ──────────────────────────────────────────────────────────────
# 主流程（toolapp 呼叫）
# ──────────────────────────────────────────────────────────────

def run_mail_send(drive, sheets, areas: List[str], yyyymm: str, log=None, test_to: str = "") -> dict:
    from .mail_notify import _open_roster

    roster = _open_roster(drive, sheets, yyyymm_to_year(yyyymm))
    try:
        ws = roster.worksheet(yyyymm)
    except Exception as exc:
        raise FileNotFoundError(f"{roster_sheet_name(yyyymm_to_year(yyyymm))} 沒有「{yyyymm}」分頁，"
                                f"請先執行「內勤薪資單通知信」") from exc

    mailbox = sender_mailbox()
    _emit(log, f"▶ 內勤薪資單寄信 {yyyymm}：寄件 {mailbox}" + (f"（測試，收件 {test_to}）" if test_to else ""))
    gmail = get_gmail_service(mailbox)

    def link_file_name(link: str) -> str:
        file_id = drive_file_id(link)
        if not file_id:
            raise ValueError(f"不是 Drive 檔案連結：{link}")
        return drive.get_file(file_id)["name"]

    return send_payslip_mails(gmail, ws, yyyymm, mailbox, areas=areas, link_file_name=link_file_name,
                              log=log, test_to=test_to)
