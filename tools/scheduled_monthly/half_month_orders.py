from __future__ import annotations

"""上下半月訂單下載與上傳。

新竹、高雄的原訂單需用地址關鍵字搜尋，因此另外依服務日期抓取已付款儲值金，按客戶姓名查詢地址並分流，
保留「原訂單」「儲值金」兩份來源檔，再產出合併後的「訂單」檔。
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import argparse
import calendar
import json
import os
import re
import unicodedata
import warnings
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any

import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

try:
    from tools.scheduled_monthly.southern_exports import export_south_sources
except ModuleNotFoundError:
    from southern_exports import export_south_sources

from tools.scheduled_monthly.excel_preservation import (
    filter_workbook_rows,
    merge_workbook_files,
    save_preserved_excel,
)

from tools.common.config_loader import load_monthly_config

try:
    from tools.common.site_login.lemon_backend import login as backend_login
except ModuleNotFoundError:  # 直接以腳本執行（cd 到此資料夾再 python xxx.py）時
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
    from tools.common.site_login.lemon_backend import login as backend_login

try:
    from tools.common.log_to_sheet import log_to_sheet
except Exception as e:
    print(f"[debug] import error: {e}", flush=True)
    try:
        from ..common.log_to_sheet import log_to_sheet
    except Exception as e2:
        print(f"[debug] relative import error: {e2}", flush=True)
        log_to_sheet = None

LOGIN_URL = "https://backend.lemonclean.com.tw/login"
EXPORT_URL = "https://backend.lemonclean.com.tw/purchase/export_order"
HEADERS = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/x-www-form-urlencoded"}
TZ = timezone(timedelta(hours=8))
GDRIVE_SCOPES = ["https://www.googleapis.com/auth/drive"]
KAOHSIUNG_MERGE_REGIONS = ["台南", "高雄"]
STORED_VALUE_MERGE_CITIES = {"新竹", "高雄"}
PHONE_LOOKUP_MAX_PAGES = 3
AREA_FOLDER_NAMES = {
    "台北": "01.台北專員", "台中": "02.台中專員", "桃園": "03.桃園專員",
    "新竹": "04.新竹專員", "高雄": "05.高雄專員",
}
AREA_ALIASES = {v: k for k, v in AREA_FOLDER_NAMES.items()}


@dataclass
class RunArgs:
    half: str | None
    period: str | None
    start: str | None
    end: str | None
    area: str
    folder_id: str
    snapshot_dir: str
    skip_snapshot: bool


def log(message: str) -> None:
    print(message, flush=True)


def tw_now() -> datetime:
    return datetime.now(TZ)


def write_monthly_log(*, function_name: str, area: str, period: str, date_text: str,
                      target: str = "", source_file: str = "", status: str,
                      message: str, traceback_text: str = "") -> None:
    if log_to_sheet is None:
        return
    try:
        log_to_sheet(
            system="月排程系統", function=function_name,
            run_type="排程" if os.getenv("GITHUB_ACTIONS") else "手動",
            area=area, period=period, date=date_text, target=target,
            source_file=source_file, status=status, message=message,
            traceback_text=traceback_text,
        )
        log("✅ 已寫入月排程 Log")
    except Exception as exc:
        log(f"⚠️ 寫入月排程 Log 失敗：{exc}")


def normalize_area(area: str | None) -> str:
    value = str(area or "all").strip()
    if value in {"", "全區", "全部", "ALL", "All", "all"}:
        return "all"
    return AREA_ALIASES.get(value, value)


def secret_value(path: list[str], default: str = "") -> str:
    try:
        value: Any = st.secrets
        for key in path:
            value = value[key]
        return str(value)
    except Exception:
        return default


def env_value(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def load_accounts() -> dict[str, dict[str, str]]:
    return {
        "台北": {"email": secret_value(["accounts", "taipei", "email"], env_value("TAIPEI_EMAIL")), "password": secret_value(["accounts", "taipei", "password"], env_value("TAIPEI_PASSWORD"))},
        "台中": {"email": secret_value(["accounts", "taichung", "email"], env_value("TAICHUNG_EMAIL")), "password": secret_value(["accounts", "taichung", "password"], env_value("TAICHUNG_PASSWORD"))},
        "桃園": {"email": secret_value(["accounts", "taoyuan", "email"], env_value("TAOYUAN_EMAIL")), "password": secret_value(["accounts", "taoyuan", "password"], env_value("TAOYUAN_PASSWORD"))},
        "新竹": {"email": secret_value(["accounts", "hsinchu", "email"], env_value("HSINCHU_EMAIL")), "password": secret_value(["accounts", "hsinchu", "password"], env_value("HSINCHU_PASSWORD"))},
        "高雄": {"email": secret_value(["accounts", "kaohsiung", "email"], env_value("KAOHSIUNG_EMAIL", env_value("HSINCHU_EMAIL"))), "password": secret_value(["accounts", "kaohsiung", "password"], env_value("KAOHSIUNG_PASSWORD", env_value("HSINCHU_PASSWORD")))},
    }


def parse_args() -> RunArgs:
    parser = argparse.ArgumentParser(description="上下半月訂單下載與上傳")
    parser.add_argument("legacy_half", nargs="?", choices=["1", "2"])
    parser.add_argument("--half", choices=["1", "2"], default=None)
    parser.add_argument("--period", default="")
    parser.add_argument("--start", default="")
    parser.add_argument("--end", default="")
    parser.add_argument("--area", default=os.getenv("TARGET_AREA", "all"))
    parser.add_argument("--folder-id", default="")
    parser.add_argument("--snapshot-dir", default="snapshots/monthly_orders")
    parser.add_argument("--skip-snapshot", action="store_true")
    args = parser.parse_args()
    cfg = load_monthly_config()
    return RunArgs(
        half=args.half or args.legacy_half,
        period=args.period.strip() or None,
        start=args.start.strip() or None,
        end=args.end.strip() or None,
        area=normalize_area(args.area),
        folder_id=args.folder_id.strip() or cfg["root_folder_id"],
        snapshot_dir=args.snapshot_dir.strip() or "snapshots/monthly_orders",
        skip_snapshot=bool(args.skip_snapshot),
    )


def get_service_account_info() -> dict[str, Any]:
    for env_name in ("GOOGLE_SERVICE_ACCOUNT", "GOOGLE_SERVICE_ACCOUNT_JSON"):
        raw = os.getenv(env_name, "").strip()
        if raw:
            return json.loads(raw)
    path = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "").strip()
    if path and Path(path).exists():
        return json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        return dict(st.secrets["GOOGLE_SERVICE_ACCOUNT"])
    except Exception as exc:
        raise RuntimeError("找不到 GOOGLE_SERVICE_ACCOUNT 設定") from exc


def get_drive_service():
    from tools.common.google_auth import preferred_credentials  # 盡量用 Jenny OAuth

    creds = preferred_credentials(GDRIVE_SCOPES, get_service_account_info)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def login(session: requests.Session, email: str, password: str) -> None:
    """登入檸檬後台（共用 tools/common/lemon_backend_login；程式結束時自動登出）。"""
    backend_login(session, email, password, login_url=LOGIN_URL, headers=HEADERS)
    log(f"✅ 登入成功：{email}")


def period_to_dates(period: str) -> tuple[str, str, str]:
    if "-" not in period:
        raise RuntimeError("期別格式錯誤，應為 202605-1 或 202605-2")
    yyyymm, half = period.split("-", 1)
    if len(yyyymm) != 6 or not yyyymm.isdigit() or half not in {"1", "2"}:
        raise RuntimeError("期別格式錯誤，應為 202605-1 或 202605-2")
    year, month = int(yyyymm[:4]), int(yyyymm[4:6])
    if half == "1":
        return f"{year}-{month:02d}-01", f"{year}-{month:02d}-15", period
    return f"{year}-{month:02d}-16", f"{year}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}", period


def resolve_dates(args: RunArgs) -> tuple[str, str, str]:
    if args.start and args.end:
        tag = args.period or f"{datetime.strptime(args.start, '%Y-%m-%d').strftime('%Y%m%d')}-{datetime.strptime(args.end, '%Y-%m-%d').strftime('%Y%m%d')}"
        return args.start, args.end, tag
    if args.period:
        return period_to_dates(args.period)
    now = tw_now()
    return period_to_dates(f"{now.year}{now.month:02d}-{args.half or ('1' if now.day <= 15 else '2')}")


def build_export_url(start: str, end: str, keyword: str = "", *, stored_value: bool = False) -> str:
    params = {
        "keyword": keyword, "name": "", "phone": "", "orderNo": "",
        "date_s": "", "date_e": "",
        "clean_date_s": start, "clean_date_e": end,
        "paid_at_s": "", "paid_at_e": "",
        "refundDateS": "", "refundDateE": "",
        "buy": "5" if stored_value else "",
        "area_id": "", "isCharge": "", "isRefund": "", "payway": "",
        "purchase_status": "1", "progress_status": "", "invoiceStatus": "",
        "otherFee": "", "orderBy": "", "p_board": "on",
    }
    return requests.Request("GET", EXPORT_URL, params=params).prepare().url


def assert_excel_content(content: bytes, content_type: str) -> None:
    if content[:2] == b"PK" or content[:4] == b"\xd0\xcf\x11\xe0":
        return
    lower_type = (content_type or "").lower()
    if any(x in lower_type for x in ("excel", "spreadsheet", "octet-stream")):
        return
    preview = content[:200].decode("utf-8", errors="ignore").replace("\n", " ")
    raise RuntimeError(f"不是 Excel，Content-Type={content_type}，內容預覽={preview}")


def download_export(session: requests.Session, start: str, end: str, keyword: str = "", *, stored_value: bool = False) -> bytes:
    res = session.get(build_export_url(start, end, keyword, stored_value=stored_value), headers=HEADERS, allow_redirects=True)
    res.raise_for_status()
    assert_excel_content(res.content, res.headers.get("Content-Type", ""))
    return res.content


def read_excel(content: bytes) -> pd.DataFrame:
    if content[:2] == b"PK":
        return pd.read_excel(BytesIO(content), engine="openpyxl")
    if content[:4] == b"\xd0\xcf\x11\xe0":
        # 優先用 calamine：xlrd 在 pandas 已棄用，且會把 OLE 解析除錯訊息印到 log
        try:
            return pd.read_excel(BytesIO(content), engine="calamine")
        except Exception:
            with open(os.devnull, "w") as devnull, warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return pd.read_excel(BytesIO(content), engine="xlrd", engine_kwargs={"logfile": devnull})
    return pd.read_excel(BytesIO(content), engine="openpyxl")


def write_excel_content(content: bytes, path: str) -> pd.DataFrame:
    df = read_excel(content)
    save_preserved_excel(content, path)
    return df


def q_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def list_child_folders(service, parent_id: str, folder_name: str) -> list[dict[str, Any]]:
    q = f"name='{q_escape(folder_name)}' and mimeType='application/vnd.google-apps.folder' and '{parent_id}' in parents and trashed=false"
    return service.files().list(q=q, fields="files(id,name,createdTime)", supportsAllDrives=True, includeItemsFromAllDrives=True, orderBy="createdTime").execute().get("files", [])


def delete_drive_file(service, file_id: str, name: str = "") -> bool:
    try:
        service.files().delete(fileId=file_id, supportsAllDrives=True).execute()
        log(f"🗑️ 已刪除舊項目：{name or file_id}")
        return True
    except HttpError as exc:
        if getattr(getattr(exc, "resp", None), "status", None) == 404:
            log(f"⚠️ 舊項目不存在，略過：{name or file_id}")
            return False
        raise


def get_or_create_single_child_folder(service, parent_id: str, folder_name: str) -> str:
    folders = list_child_folders(service, parent_id, folder_name)
    if folders:
        keep = folders[0]
        for duplicate in folders[1:]:
            delete_drive_file(service, duplicate["id"], duplicate.get("name", folder_name))
        log(f"📁 使用既有資料夾：{folder_name} / {keep['id']}")
        return keep["id"]
    created = service.files().create(body={"name": folder_name, "mimeType": "application/vnd.google-apps.folder", "parents": [parent_id]}, fields="id,name", supportsAllDrives=True).execute()
    log(f"📁 已建立資料夾：{folder_name} / {created['id']}")
    return created["id"]


def resolve_area_folder(service, root_folder_id: str, city: str) -> str:
    folder_name = AREA_FOLDER_NAMES.get(city)
    if not folder_name:
        raise RuntimeError(f"找不到地區資料夾名稱設定：{city}")
    folder_id = get_or_create_single_child_folder(service, root_folder_id, folder_name)
    log(f"📁 區域資料夾：{city} / {folder_name} / {folder_id}")
    return folder_id


def list_files_in_folder(service, parent_folder_id: str, filename: str) -> list[dict[str, Any]]:
    q = f"name='{q_escape(filename)}' and '{parent_folder_id}' in parents and trashed=false"
    return service.files().list(q=q, fields="files(id,name,webViewLink,mimeType,createdTime)", supportsAllDrives=True, includeItemsFromAllDrives=True, orderBy="createdTime", pageSize=100).execute().get("files", [])


def upload_to_gdrive(service, local_path: str, parent_folder_id: str) -> str:
    filename = os.path.basename(local_path)
    for existing in list_files_in_folder(service, parent_folder_id, filename):
        delete_drive_file(service, existing["id"], existing.get("name", filename))
    created = service.files().create(
        body={"name": filename, "parents": [parent_folder_id]},
        media_body=MediaFileUpload(local_path, resumable=True),
        fields="id,name,webViewLink", supportsAllDrives=True,
    ).execute()
    log(f"☁️ 已上傳新檔：{created['name']} → folder_id={parent_folder_id} {created.get('webViewLink', '')}".strip())
    return created["id"]


def export_original(session: requests.Session, city: str, start: str, end: str) -> pd.DataFrame:
    if city == "高雄":
        frames: list[pd.DataFrame] = []
        for region in KAOHSIUNG_MERGE_REGIONS:
            try:
                df = read_excel(download_export(session, start, end, region))
                if not df.empty:
                    frames.append(df)
                    log(f"✅ {region} 原訂單抓到 {len(df)} 筆")
            except Exception as exc:
                log(f"⚠️ {region} 原訂單略過：{exc}")
        return pd.concat(frames, ignore_index=True).drop_duplicates() if frames else pd.DataFrame()
    keyword = "新竹" if city == "新竹" else ""
    return read_excel(download_export(session, start, end, keyword))


def purchase_records(session: requests.Session, max_pages: int = 1000, partial: bool = False,
                     **filters) -> list[dict[str, Any]]:
    """讀取訂單搜尋的全部分頁；登入失效或資料格式異常時停止。
    partial=True：超過 max_pages 頁時回傳已讀到的部分（手機查分區用，常客訂單本來就多）。"""
    records = []
    for page in range(1, max_pages + 1):
        res = session.get(
            EXPORT_URL.rsplit("/", 1)[0], params={**filters, "page": page},
            headers=HEADERS, allow_redirects=True, timeout=60,
        )
        res.raise_for_status()
        match = re.search(r"purchaseList\s*:\s*", res.text)
        if "login" in res.url.lower() or not match:
            raise RuntimeError("訂單搜尋未取得 purchaseList，請確認登入狀態")
        payload, _ = json.JSONDecoder().raw_decode(res.text[match.end():].lstrip())
        if not isinstance(payload.get("data"), list):
            raise RuntimeError("訂單搜尋資料格式異常")
        records.extend(payload["data"])
        if page >= int(payload.get("last_page", 1)):
            return records
    if partial:
        return records
    raise RuntimeError(f"訂單搜尋超過 {max_pages} 頁，停止避免漏資料")


def _customer_key(value: Any) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or "")))


def _address_city(address: Any) -> str:
    text = _customer_key(address).replace("臺", "台")
    if text.startswith(("新竹市", "新竹縣")):
        return "新竹"
    if text.startswith(("台南市", "高雄市")):
        return "高雄"
    return "其他" if text else ""


class CityUnresolved(RuntimeError):
    """儲值金訂單地址無法歸類到新竹／高雄：只略過該筆並事後通知，不中斷整個排程。"""


# 本次執行中無法歸類而被略過的儲值金訂單，跑完後統一告知
UNRESOLVED_STORED_VALUE: list[dict[str, str]] = []


def _order_recency(item: dict[str, Any]) -> tuple[str, str, str]:
    """訂單新舊排序用：服務日期、付款日期、建立日期（後台日期字串可直接比大小）。"""
    return tuple(str(item.get(k) or "")[:19] for k in ("date_clean", "paid_at", "created_at"))


def area_by_phone(session: requests.Session, phone: Any) -> str:
    """用手機號碼查訂單，取最近一筆地址能分出新竹／高雄（含台南）的訂單決定歸屬；查不到回傳空字串。"""
    digits = re.sub(r"\D", "", str(phone or ""))
    if len(digits) == 9:
        digits = "0" + digits
    if len(digits) < 9:
        return ""
    # 常客（VIP）訂單很多，超過幾頁很正常（2026-12-01 有 10 位因此略過）：只讀前幾頁，
    # 下面再逐筆核對手機號碼，所以就算搜尋條件沒套用，也不會把別人的訂單算進來
    records = purchase_records(session, max_pages=PHONE_LOOKUP_MAX_PAGES, partial=True, phone=digits, p_board="on")
    items = [item for item in records
             if re.sub(r"\D", "", str(item.get("phone") or "")).endswith(digits[-9:])]
    for item in sorted(items, key=_order_recency, reverse=True):
        city = _address_city(item.get("address"))
        if city in ("新竹", "高雄"):
            return city
    return ""


def stored_value_customer_city(session: requests.Session, order: dict[str, Any]) -> str:
    """姓名搜尋不帶期別／品項／付款限制，並核對會員或電話避免同名誤配。
    歷史地址分不出新竹或高雄（都沒有、或兩邊都有）時，改用手機號碼查近期訂單決定。"""
    name = str(order.get("name") or "").strip()
    if not name:
        raise CityUnresolved(f"儲值金訂單 {order.get('order_no')} 缺少客戶姓名")
    member_id = str(order.get("member_id") or "")
    phone = re.sub(r"\D", "", str(order.get("phone") or ""))
    cities = set()
    for item in purchase_records(session, name=name, p_board="on"):
        if _customer_key(item.get("name")) != _customer_key(name):
            continue
        if member_id and member_id != "0":
            if str(item.get("member_id") or "") != member_id:
                continue
        elif phone and re.sub(r"\D", "", str(item.get("phone") or "")) != phone:
            continue
        city = _address_city(item.get("address"))
        if city:
            cities.add(city)
    south = cities & {"新竹", "高雄"}
    if len(south) == 1:
        # 歷史地址只出現新竹或高雄（台南歸高雄）其中一區，另外的是「其他」（例如地址沒寫「新竹縣」的竹北、或曾經訂過別區）：
        # 歸那一區（2026-11-15 有一位客戶歷史地址 ['其他', '新竹'] 讓新竹／高雄整份上半月訂單失敗）
        if len(cities) > 1:
            log(f"📍 {name}（{order.get('order_no')}）歷史地址 {sorted(cities)}，只有一區是新竹／高雄，歸 {next(iter(south))}")
        return south.pop()
    # 新竹、高雄兩邊都有或都沒有 → 用手機號碼查訂單管理近期訂單確認
    by_phone = area_by_phone(session, phone)
    if by_phone:
        log(f"📞 {name}（{order.get('order_no')}）地址分不出新竹／高雄 {sorted(cities)}，依手機近期訂單歸 {by_phone}")
        return by_phone
    if len(cities) != 1:  # 新竹＋高雄都有、或完全查不到地址：無法歸類，略過並事後通知
        raise CityUnresolved(f"儲值金訂單 {order.get('order_no')}（{name}）地址無法唯一分區：{sorted(cities)}，請至訂單管理確認")
    return cities.pop()  # 只有「其他」：屬其他地區，不併入新竹／高雄


def export_stored_value(session: requests.Session, city: str, start: str, end: str) -> pd.DataFrame:
    """只併入本服務期間、已付款，且客戶地址屬於目標地區的儲值金訂單。"""
    records = purchase_records(
        session, clean_date_s=start, clean_date_e=end,
        buy="5", purchase_status="1", p_board="on",
    )
    selected = set()
    cache = {}
    for order in records:
        key = (_customer_key(order.get("name")), str(order.get("member_id") or ""), str(order.get("phone") or ""))
        if key not in cache:
            try:
                cache[key] = stored_value_customer_city(session, order)
            except CityUnresolved as exc:
                cache[key] = ""
                log(f"⚠️ {exc}；先略過，跑完後再通知")
                reason = str(exc)
                cache[key + ("reason",)] = reason
        if not cache[key]:
            UNRESOLVED_STORED_VALUE.append({
                "city": city,
                "order_no": str(order.get("order_no") or "").strip(),
                "name": str(order.get("name") or "").strip(),
                "phone": str(order.get("phone") or "").strip(),
                "reason": cache.get(key + ("reason",), ""),
            })
            continue
        if cache[key] == city:
            order_no = str(order.get("order_no") or "").strip()
            if not order_no:
                raise RuntimeError("儲值金訂單缺少訂單編號")
            selected.add(order_no)
    content = download_export(session, start, end, stored_value=True)
    df = read_excel(content)
    if df.empty:
        if selected:
            raise RuntimeError("儲值金搜尋有資料但匯出為空，停止上傳")
        df.attrs["source_content"] = content
        df.attrs["selected_order_numbers"] = selected
        return df
    columns = [col for col in df.columns if _customer_key(col) in {"訂單編號", "訂單號碼"}]
    if len(columns) != 1:
        raise RuntimeError("儲值金匯出找不到唯一的訂單編號欄")
    order_numbers = df[columns[0]].fillna("").astype(str).str.strip()
    if selected - set(order_numbers):
        raise RuntimeError("儲值金搜尋與匯出訂單不一致，停止上傳")
    result = df.loc[order_numbers.isin(selected)].copy()
    result.attrs["source_content"] = content
    result.attrs["selected_order_numbers"] = selected
    log(f"✅ {city} 儲值金地址核對：候選 {len(records)} 筆 → 本區 {len(result)} 筆")
    return result


def save_snapshot(local_path: str, snapshot_root: str, tag: str, meta: dict[str, Any]) -> None:
    snapshot_dir = Path(snapshot_root) / tag
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    target = snapshot_dir / Path(local_path).name
    shutil.copy2(local_path, target)
    target.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"🧾 已更新 GitHub snapshot：{target}")


def persist_file(service, path: str, folder_id: str, args: RunArgs, tag: str, city: str, start: str, end: str, kind: str) -> None:
    upload_to_gdrive(service, path, folder_id)
    if not args.skip_snapshot:
        save_snapshot(path, args.snapshot_dir, tag, {
            "city": city, "tag": tag, "start": start, "end": end, "kind": kind,
            "root_folder_id": args.folder_id, "tag_folder_id": folder_id,
            "generated_at": tw_now().strftime("%Y-%m-%d %H:%M:%S"),
        })


def check_uninvoiced(city: str, df: pd.DataFrame) -> list[dict[str, str]]:
    """已付款未開發票、已加收／已退款資料沒填完整的訂單（只提醒，不影響下載結果）。"""
    from tools.scheduled_monthly.uninvoiced_check import find_uninvoiced, summary_lines

    try:
        items = find_uninvoiced(df)
    except Exception as exc:
        log(f"⚠️ {city} 訂單資料檢查失敗：{exc}")
        return []
    if items:
        log(f"⚠️ {city} 已付款未開發票／加收、退款資料待補 {len(items)} 筆：")
        for line in summary_lines(city, items):
            log("   " + line)
    else:
        log(f"✅ {city} 沒有未開發票、加收／退款資料待補的訂單")
    return items


def notify_uninvoiced(tag: str, found: dict[str, list[dict[str, str]]]) -> None:
    """有未開發票就在 Jenny 行事曆建提醒（當天同類提醒只留最新一則）。"""
    from tools.scheduled_monthly.uninvoiced_check import REMINDER_PREFIX, summary_lines

    total = sum(len(v) for v in found.values())
    if not total:
        return
    lines = [line for city, items in found.items() for line in summary_lines(city, items)]
    title = f"{REMINDER_PREFIX}：{tag} {total} 筆"
    body = "\n".join([f"{tag} 上下半月訂單下載後檢查：已付款未開發票、已加收／已退款欄位沒填完整", ""] + lines +
                      ["", "請到後台補開發票或補填加收／退款資料（上傳的訂單檔已用底色標出：淺黃＝加收／退款，淺紅＝缺的格子）。"])
    try:
        from tools.orders_system import calendar_notify

        calendar_notify.create_notify_event(summary=title, description=body, start=tw_now() + timedelta(minutes=30),
                                            attendee="", reminder_minutes=[20, 10], replace_prefix=REMINDER_PREFIX)
        log(f"已建行事曆提醒：{title}")
    except Exception as exc:
        log(f"⚠️ 建立未開發票提醒失敗：{exc}")


def unresolved_lines(items: list[dict[str, str]]) -> list[str]:
    return [f"- {i['order_no']}（{i['name']} {i['phone']}）{i['reason']}" for i in items]


def notify_unresolved(tag: str, items: list[dict[str, str]]) -> None:
    """儲值金訂單地址無法歸類：log 列出，並在 Jenny 行事曆建提醒。"""
    if not items:
        return
    lines = unresolved_lines(items)
    log(f"\n⚠️ 儲值金訂單地址無法歸類 {len(items)} 筆，已略過未併入任何地區，請到訂單管理確認後手動處理：")
    for line in lines:
        log("   " + line)
    prefix = "儲值金地址待確認"
    title = f"{prefix}：{tag} {len(items)} 筆"
    body = "\n".join([f"{tag} 上下半月訂單：以下儲值金訂單在訂單管理查不出是新竹或高雄（含台南），已先略過", ""] + lines +
                      ["", "請到後台訂單管理確認客戶地址，再手動歸入正確地區。"])
    try:
        from tools.orders_system import calendar_notify

        calendar_notify.create_notify_event(summary=title, description=body, start=tw_now() + timedelta(minutes=30),
                                            attendee="", reminder_minutes=[20, 10], replace_prefix=prefix)
        log(f"已建行事曆提醒：{title}")
    except Exception as exc:
        log(f"⚠️ 建立儲值金地址待確認提醒失敗：{exc}")


def process_city(city: str, args: RunArgs, accounts: dict[str, dict[str, str]], service, start: str, end: str, tag: str) -> list[dict[str, str]]:
    session = requests.Session()
    acc = accounts[city]
    log(f"\n=== 處理 {city} ===")
    login(session, acc["email"], acc["password"])
    area_folder_id = resolve_area_folder(service, args.folder_id, city)
    tag_folder_id = get_or_create_single_child_folder(service, area_folder_id, tag)
    log(f"📁 期別資料夾：{tag} / {tag_folder_id}")

    status, message, source_files = "失敗", "", []
    uninvoiced: list[dict[str, str]] = []
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            south_paths = []
            original_merged_path = ""
            original_content = b""
            if city == "高雄":
                original_df, south_paths, original_merged_path = export_south_sources(
                    lambda region: download_export(session, start, end, region),
                    temp_dir, tag, "訂單",
                )
            else:
                keyword = "新竹" if city == "新竹" else ""
                original_content = download_export(session, start, end, keyword)
                original_df = read_excel(original_content)

            if city in STORED_VALUE_MERGE_CITIES:
                stored_df = export_stored_value(session, city, start, end)
                if city == "高雄":
                    for path in south_paths:
                        persist_file(service, path, tag_folder_id, args, tag, city, start, end, "原訂單")
                        source_files.append(os.path.basename(path))
                else:
                    original_path = os.path.join(temp_dir, f"{tag}原訂單-{city}.xlsx")
                    save_preserved_excel(original_content, original_path)
                    persist_file(service, original_path, tag_folder_id, args, tag, city, start, end, "原訂單")
                    source_files.append(os.path.basename(original_path))

                stored_path = os.path.join(temp_dir, f"{tag}儲值金-{city}.xlsx")
                stored_source_path = os.path.join(temp_dir, f"{tag}儲值金來源-{city}.xlsx")
                stored_content = stored_df.attrs.get("source_content")
                selected_orders = set(stored_df.attrs.get("selected_order_numbers") or [])
                if not isinstance(stored_content, bytes):
                    raise RuntimeError("儲值金來源檔遺失，停止避免改寫公式或內容")
                save_preserved_excel(stored_content, stored_source_path)
                filter_workbook_rows(stored_source_path, stored_path, selected_orders)
                persist_file(service, stored_path, tag_folder_id, args, tag, city, start, end, "儲值金")
                source_files.append(os.path.basename(stored_path))
                log(f"✅ {city} 儲值金抓到 {len(stored_df)} 筆（服務日期 {start} ~ {end} / 儲值金 / 已付款 / 客戶地址核對）")

                final_path = os.path.join(temp_dir, f"{tag}-訂單-高雄.xlsx" if city == "高雄" else f"{tag}訂單-{city}.xlsx")
                original_source_path = original_merged_path if city == "高雄" else original_path
                merge_workbook_files([original_source_path, stored_path], final_path)
                final_df = pd.read_excel(final_path, engine="openpyxl")
                merged_count = len(final_df)
                log(f"✅ {city} 合併完成：原訂單 {len(original_df)} + 儲值金 {len(stored_df)} → 合併 {merged_count} 筆")
                uninvoiced = check_uninvoiced(city, final_df)
            else:
                if original_df.empty:
                    status, message = "成功", "本期無資料，略過上傳"
                    return []
                uninvoiced = check_uninvoiced(city, original_df)
                final_path = os.path.join(temp_dir, f"{tag}訂單-{city}.xlsx")
                save_preserved_excel(original_content, final_path)

            try:  # 有加收／退款狀態的列加底色、缺的格子紅底
                from tools.scheduled_monthly.uninvoiced_check import highlight_workbook

                colored = highlight_workbook(final_path)
                if colored:
                    log(f"🎨 {city} 訂單檔已標底色 {colored} 列（加收／退款狀態、缺的欄位）")
            except Exception as exc:
                log(f"⚠️ {city} 訂單檔標底色失敗：{exc}")
            persist_file(service, final_path, tag_folder_id, args, tag, city, start, end, "訂單")
            source_files.append(os.path.basename(final_path))
            status = "成功"
            message = "已上傳：" + "、".join(source_files)
            city_unresolved = [i for i in UNRESOLVED_STORED_VALUE if i["city"] == city]
            if city_unresolved:
                message += f"；⚠️ 儲值金地址無法歸類已略過 {len(city_unresolved)} 筆：" + "、".join(
                    i["order_no"] for i in city_unresolved[:20])
            if uninvoiced:
                message += f"；⚠️ 未開發票／加收、退款資料待補 {len(uninvoiced)} 筆：" + "、".join(
                    i["訂單編號"] for i in uninvoiced[:20])
            return uninvoiced
    except Exception as exc:
        message = str(exc)
        raise
    finally:
        write_monthly_log(
            function_name="上下半月訂單", area=city, period=tag,
            date_text=f"{start} ~ {end}", target=f"folder_id={tag_folder_id}",
            source_file="、".join(source_files), status=status, message=message,
        )


def resolve_cities(args: RunArgs, accounts: dict[str, dict[str, str]]) -> list[str]:
    if args.area == "all":
        return [city for city in ["台北", "台中", "桃園", "新竹", "高雄"] if city in accounts]
    if args.area not in accounts:
        raise RuntimeError(f"找不到地區帳號設定：{args.area}")
    return [args.area]


def main() -> None:
    args = parse_args()
    start, end, tag = resolve_dates(args)
    log(f"📌 期別：{tag}")
    log(f"📌 日期：{start} ~ {end}")
    log(f"📌 執行區域：{args.area}")
    log(f"📌 月排程總根目錄：{args.folder_id}")
    accounts = load_accounts()
    service = get_drive_service()
    failed: list[tuple[str, str]] = []
    succeeded: list[str] = []
    uninvoiced: dict[str, list[dict[str, str]]] = {}
    for city in resolve_cities(args, accounts):
        try:
            uninvoiced[city] = process_city(city, args, accounts, service, start, end, tag) or []
            succeeded.append(city)
        except Exception as exc:
            log(f"❌ {city} 失敗：{exc}")
            failed.append((city, str(exc)))
            if args.area != "all":
                raise
    log(f"\n✅ 成功地區：{', '.join(succeeded) if succeeded else '無'}")
    notify_uninvoiced(tag, uninvoiced)
    unique_unresolved = list({i["order_no"]: i for i in UNRESOLVED_STORED_VALUE}.values())
    notify_unresolved(tag, unique_unresolved)
    if failed:
        for city, message in failed:
            log(f"- {city}: {message}")
        raise RuntimeError(f"上下半月訂單有失敗地區：{failed}")
    log("🎉 half_month_orders.py 全部完成")


if __name__ == "__main__":
    main()
