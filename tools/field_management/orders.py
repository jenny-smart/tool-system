from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml
from tools.common.google_auth import get_google_credentials
from googleapiclient.discovery import build

try:
    from .google_sheet_reader import read_drive_spreadsheet_values
except ImportError:
    from google_sheet_reader import read_drive_spreadsheet_values

try:
    from .logger import log
except ImportError:
    from logger import log

# ★ 新增
from tools.common.log_to_sheet import write_target_log


SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
]


TZ = timezone(timedelta(hours=8))


def today_yyyymmdd() -> str:
    return datetime.now(TZ).strftime("%Y%m%d")


def add_month_same_day_yyyymmdd(date_key: str, months: int = 1) -> str:
    year = int(date_key[:4])
    month = int(date_key[4:6]) + months
    day = int(date_key[6:8])

    while month > 12:
        year += 1
        month -= 12

    while month < 1:
        year -= 1
        month += 12

    return f"{year}{month:02d}{day:02d}"


def normalize_file_name(name: str) -> str:
    name = str(name or "")
    name = re.sub(r"\.(xlsx|xls|csv)$", "", name, flags=re.I)
    name = name.replace("－", "-").replace("–", "-").replace("—", "-")
    name = re.sub(r"\s+", "", name)
    return name.strip()


def get_service_account_info() -> dict[str, Any]:
    raw = os.getenv("GOOGLE_SERVICE_ACCOUNT", "").strip()
    if raw:
        try:
            return json.loads(raw)
        except Exception:
            pass

    raw_json = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if raw_json:
        return json.loads(raw_json)

    path = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "").strip()
    if path and Path(path).exists():
        return json.loads(Path(path).read_text(encoding="utf-8"))

    try:
        import streamlit as st

        for key in ["GOOGLE_SERVICE_ACCOUNT", "gcp_service_account"]:
            try:
                info = dict(st.secrets[key])
                if info:
                    return info
            except Exception:
                pass
    except Exception:
        pass

    raise RuntimeError("找不到 GOOGLE_SERVICE_ACCOUNT 設定")


def get_credentials():
    return get_google_credentials()


def get_drive_service():
    return build(
        "drive",
        "v3",
        credentials=get_credentials(),
        cache_discovery=False,
    )


def get_sheets_service():
    return build(
        "sheets",
        "v4",
        credentials=get_credentials(),
        cache_discovery=False,
    )


def load_system_config(system_name: str = "外場日排程系統") -> dict[str, Any]:
    config_path = Path("config/systems.yaml")

    if not config_path.exists():
        raise RuntimeError("找不到 config/systems.yaml")

    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    for system in data.get("systems", []):
        if system.get("name") == system_name:
            return system

    raise RuntimeError(f"systems.yaml 找不到系統：{system_name}")


def get_folder_id(
    cfg: dict[str, Any],
    folder_type: str,
    area: str | None = None,
) -> str:
    value = cfg.get("folder_ids", {}).get(folder_type)

    if isinstance(value, dict):
        value = value.get(area or "")

    if not value:
        raise RuntimeError(f"尚未設定資料夾 ID：{folder_type} / {area}")

    return str(value).strip()


def get_spreadsheet_id(
    cfg: dict[str, Any],
    sheet_type: str,
    area: str,
) -> str:
    value = cfg.get("spreadsheet_ids", {}).get(sheet_type, {}).get(area)

    if not value:
        raise RuntimeError(f"尚未設定試算表 ID：{sheet_type} / {area}")

    return str(value).strip()


def area_list_from_config(cfg: dict[str, Any]) -> list[str]:
    if cfg.get("areas"):
        return list(cfg["areas"])

    for key in ["roster", "salary", "office"]:
        mapping = cfg.get("spreadsheet_ids", {}).get(key)
        if isinstance(mapping, dict):
            return list(mapping.keys())

    return ["台北", "台中"]


def list_files_in_folder(drive, folder_id: str) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    token = None

    while True:
        res = drive.files().list(
            q=f"'{folder_id}' in parents and trashed=false",
            fields="nextPageToken,files(id,name,mimeType,webViewLink,modifiedTime)",
            pageSize=1000,
            pageToken=token,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        ).execute()

        files.extend(res.get("files", []))
        token = res.get("nextPageToken")

        if not token:
            return files


def find_file_by_possible_names(
    drive,
    folder_id: str,
    possible_names: list[str],
) -> dict[str, Any]:
    targets = [normalize_file_name(name) for name in possible_names]
    candidates: list[str] = []

    for file in list_files_in_folder(drive, folder_id):
        name = file.get("name", "")
        candidates.append(name)

        if normalize_file_name(name) in targets:
            return file

    raise RuntimeError(
        "找不到來源檔案："
        + " / ".join(possible_names)
        + "；資料夾內目前檔案："
        + "、".join(candidates[:80])
    )


def ensure_rectangular(
    values: list[list[Any]],
    cols: int | None = None,
) -> list[list[Any]]:
    if not values:
        return []

    max_cols = cols or max(len(row) for row in values)
    output: list[list[Any]] = []

    for row in values:
        new_row = list(row[:max_cols])
        while len(new_row) < max_cols:
            new_row.append("")
        output.append(new_row)

    return output


def read_file_values(drive, sheets, file: dict[str, Any]) -> list[list[Any]]:
    return read_drive_spreadsheet_values(drive, sheets, file)


def is_blank_row(row: list[Any]) -> bool:
    return all(str(value).strip() == "" for value in row)


def clear_range(sheets, spreadsheet_id: str, range_name: str) -> None:
    sheets.spreadsheets().values().clear(
        spreadsheetId=spreadsheet_id,
        range=range_name,
        body={},
    ).execute()


def write_values(
    sheets,
    spreadsheet_id: str,
    range_name: str,
    values: list[list[Any]],
) -> None:
    if not values:
        return

    sheets.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=range_name,
        valueInputOption="USER_ENTERED",
        body={"values": values},
    ).execute()


def clear_and_write_values(
    sheets,
    spreadsheet_id: str,
    range_name: str,
    values: list[list[Any]],
) -> None:
    clear_range(sheets, spreadsheet_id, range_name)
    write_values(sheets, spreadsheet_id, range_name, values)


TARGET_SHEET_NAME = "訂單資料"


def update_staff_orders(cfg, area, date_key, drive, sheets, source_folder_id, this_month_values) -> str:
    """在當年度「內勤工作表單」重寫「專員訂單」（上個月 1 日～今天）。"""
    try:
        from .staff_orders import (build_staff_orders, previous_month_file_dates,
                                   read_staff_orders, write_staff_orders)
    except ImportError:
        from staff_orders import (build_staff_orders, previous_month_file_dates,
                                  read_staff_orders, write_staff_orders)
    from tools.common.year_roots import choose_file_id

    prev_values = None
    prev_source = ""
    for d in previous_month_file_dates(date_key):
        base = f"{d}訂單-{area}"
        try:
            prev_file = find_file_by_possible_names(drive, source_folder_id,
                                                    [base, f"{base}.xlsx", f"{base}.xls", f"{base}.csv"])
        except Exception:
            continue
        prev_values = read_file_values(drive, sheets, prev_file)
        prev_source = prev_file.get("name", base)
        break

    office_id = choose_file_id("內勤工作表單", area, get_spreadsheet_id(cfg, "office", area),
                               year=int(date_key[:4]))
    if prev_values is None:
        # 月底清理已把上個月的匯出檔丟到垃圾桶 → 改用昨天寫好的「專員訂單」（跨年讀前一年的表）
        prev_year = int(previous_month_file_dates(date_key)[0][:4])
        prev_office_id = office_id if prev_year == int(date_key[:4]) else choose_file_id(
            "內勤工作表單", area, get_spreadsheet_id(cfg, "office", area), year=prev_year)
        prev_values = read_staff_orders(sheets, prev_office_id)
        if prev_values is not None:
            prev_source = f"{prev_year} 內勤工作表單原有的「專員訂單」"
    if prev_values is None:
        log("⚠ 專員訂單：找不到上個月最後幾天的匯出檔，也沒有原本的專員訂單，只列本月訂單")
    else:
        log(f"專員訂單：上個月資料取自 {prev_source}")
    values = build_staff_orders(this_month_values, prev_values, date_key)
    n = write_staff_orders(sheets, office_id, values, log)
    return f"專員訂單 {n} 筆" + ("" if prev_values is not None else "（缺上個月）")


def normalize_date_sort_value(value: Any) -> Any:
    if value is None or str(value).strip() == "":
        return 999999999999

    if isinstance(value, datetime):
        return value.timestamp()

    text = (
        str(value)
        .strip()
        .replace("年", "/")
        .replace("月", "/")
        .replace("日", "")
        .replace(".", "/")
        .replace("-", "/")
    )

    date_part = text.split(" ")[0]

    try:
        return datetime.strptime(date_part, "%Y/%m/%d").timestamp()
    except Exception:
        return 999999999999


def sort_order_values(values: list[list[Any]]) -> list[list[Any]]:
    if not values:
        return values

    header = values[0]
    body = values[1:]

    body.sort(
        key=lambda row: (
            normalize_date_sort_value(row[7] if len(row) > 7 else ""),
            str(row[12] if len(row) > 12 else ""),
        )
    )

    return [header] + body


def run_orders_for_area(
    cfg: dict[str, Any],
    area: str,
    date_key: str,
    run_type: str = "手動",      # ★ 新增
) -> None:
    drive = get_drive_service()
    sheets = get_sheets_service()

    source_folder_id = get_folder_id(cfg, "order", area)
    # 執行日所屬年度的「YYYY專員薪資相關」（roster_raise → staff_profile → orders 會循環 import，故在此才載入）
    try:
        from .roster_raise import year_file_id
    except ImportError:
        from roster_raise import year_file_id
    target_spreadsheet_id = year_file_id(get_spreadsheet_id(cfg, "salary", area), date_key[:6])

    file_base = f"{date_key}訂單-{area}"
    source_file_name = ""                                             # ★
    status = "失敗"                                                   # ★
    message = ""                                                      # ★
    target_location = f"{TARGET_SHEET_NAME}!A:ZZ"

    try:
        log(f"開始處理訂單資料：{file_base}")

        file = find_file_by_possible_names(
            drive,
            source_folder_id,
            [
                file_base,
                f"{file_base}.xlsx",
                f"{file_base}.xls",
                f"{file_base}.csv",
            ],
        )
        source_file_name = file.get("name", "")                      # ★

        raw_values = read_file_values(drive, sheets, file)
        sorted_values = sort_order_values(raw_values)
        values = ensure_rectangular(sorted_values)

        if not values:
            raise RuntimeError(f"訂單資料沒有內容：{file_base}")

        clear_and_write_values(
            sheets,
            target_spreadsheet_id,
            target_location,
            values,
        )

        status = "成功"                                               # ★
        message = f"rows={len(values)}"                             # ★
        log(f"完成：{source_file_name} → {target_location} / {message}")

        # 專員訂單（給專員作業系統加減時選訂單）；失敗不影響外場訂單
        try:
            message += "；" + update_staff_orders(cfg, area, date_key, drive, sheets, source_folder_id, raw_values)
        except Exception as e:
            message += f"；專員訂單失敗：{e}"
            log(f"⚠ 專員訂單失敗：{e}")

    except Exception as e:
        status = "失敗"                                              # ★
        message = str(e)                                            # ★
        log(f"失敗：{file_base} / {message}")
        raise

    finally:
        # ★ 目標執行檔打卡
        write_target_log(
            target_spreadsheet_id=target_spreadsheet_id,
            system_name="外場排程系統",
            function_name="外場訂單",
            run_type=run_type,
            area=area,
            date=date_key,
            target_location=target_location,
            source_file=source_file_name,
            status=status,
            message=message,
        )


def main(
    date_key: str | None = None,
    area: str | None = None,
    system_name: str = "外場日排程系統",
    run_type: str = "手動",      # ★ 新增
) -> None:
    cfg = load_system_config(system_name)
    date_key = date_key or today_yyyymmdd()

    areas = [area] if area else area_list_from_config(cfg)

    for current_area in areas:
        run_orders_for_area(cfg, current_area, date_key, run_type)  # ★

    log("orders.py 全部完成")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=today_yyyymmdd())
    parser.add_argument("--area", default="")
    parser.add_argument("--system-name", default="外場日排程系統")
    parser.add_argument("--run-type", default="手動")               # ★ 新增

    args = parser.parse_args()

    main(
        args.date,
        args.area or None,
        args.system_name,
        args.run_type,                                              # ★
    )
