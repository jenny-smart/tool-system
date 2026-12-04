from __future__ import annotations

# ============================================================
# tools/field_management/roster_raise.py
#
# 從「新增名冊及調薪.gs」（GAS，📋 新增名冊選單）移植而來：
#   1. 新增專員名冊（複製上期名冊，把離職人員移到離職名冊）
#   2. 新增調薪資料（複製上期調薪資料，重建 B/K/N 欄公式）
#   3. 調薪工作表轉為值
#
# GAS 用 SpreadsheetApp 的 UI（ui.prompt / sheet.copyTo）操作試算表；
# 這裡改用 Google Sheets API（batchUpdate duplicateSheet / values），
# 由 toolapp.py 主控台「🗂️ 執行系統＝外場排程系統」下的
# 【月排程】新增專員名冊／新增專員調薪 直接呼叫。
# ============================================================

import argparse
import re
from datetime import datetime, timedelta, timezone
from typing import Any

try:
    from .staff_profile import (
        clear_range,
        get_drive_service,
        get_sheets_service,
        get_spreadsheet_id,
        load_system_config,
        write_values,
    )
except ImportError:
    from staff_profile import (
        clear_range,
        get_drive_service,
        get_sheets_service,
        get_spreadsheet_id,
        load_system_config,
        write_values,
    )

try:
    from .google_sheet_reader import execute_with_retry
except ImportError:
    from google_sheet_reader import execute_with_retry

try:
    from .logger import log
except ImportError:
    from logger import log

from tools.common.log_to_sheet import write_target_log
from tools.common.year_files import file_for_year


SYSTEM_NAME = "外場排程系統"

HEADER_ROWS = 1
LEAVE_SHEET_NAME = "離職名冊"
ROSTER_SHEET_SUFFIX = "專員名冊"
RAISE_SHEET_SUFFIX = "調薪資料"
RAISE_IMPORT_MAX_ROW = 150
RAISE_FORMULA_COL_LETTER = "N"
RAISE_VALUE_END_COL_LETTER = "AE"
# 會拿 N 欄（排班時數）比大小的欄位：O 時數津貼、AA:AF 大掃除承攬費
RAISE_HOURS_DEPENDENT_START = "O"
RAISE_HOURS_DEPENDENT_END = "AF"
SCHEDULE_STATS_SHEET = "{year}排班統計表"   # 在名冊檔；B 欄姓名，D 欄起依序 1～12 月

# 公式裡「N3>=190」這類直接比較：Sheets 中文字（含 "0"、""）永遠大於數字，
# N 欄若是文字就會被判成最高級距（例：O 欄 4560）。改成 N(N3)>=190，文字一律視為 0。
_HOURS_COMPARE_PATTERN = re.compile(
    r"(?<!N\()(?<![A-Za-z0-9_$.])(\$?N\$?\d+)(?=\s*(?:>=|<=|<>|>|<|=))"
)


# ────────────────────────────────────────────────────────────
# 共用工具
# ────────────────────────────────────────────────────────────

TZ = timezone(timedelta(hours=8))


def today_ym() -> str:
    return datetime.now(TZ).strftime("%Y%m")


def get_previous_ym(ym: str) -> str:
    year = int(ym[:4])
    month = int(ym[4:6]) - 1

    if month < 1:
        month = 12
        year -= 1

    return f"{year}{month:02d}"


def validate_ym(ym: str) -> None:
    if not re.fullmatch(r"\d{6}", str(ym or "")):
        raise ValueError(f"月份格式錯誤，請輸入 6 碼，例如：202604（收到：{ym}）")


def get_sheet_props_list(sheets, spreadsheet_id: str) -> list[dict[str, Any]]:
    meta = execute_with_retry(
        sheets.spreadsheets().get(
            spreadsheetId=spreadsheet_id,
            fields="sheets(properties(sheetId,title,index))",
        )
    )
    return [s["properties"] for s in meta.get("sheets", [])]


def find_sheet_props(props_list: list[dict[str, Any]], title: str) -> dict[str, Any] | None:
    for props in props_list:
        if props.get("title") == title:
            return props
    return None


def duplicate_sheet(
    sheets,
    spreadsheet_id: str,
    source_sheet_id: int,
    new_name: str,
    insert_index: int,
) -> int:
    """在同一份試算表內複製工作表（對應 GAS sheet.copyTo(ss).setName(...)），
    並直接插入到 insert_index（對應 ss.moveActiveSheet 把新表移到來源表左方）。
    """
    res = execute_with_retry(
        sheets.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={
                "requests": [
                    {
                        "duplicateSheet": {
                            "sourceSheetId": source_sheet_id,
                            "insertSheetIndex": insert_index,
                            "newSheetName": new_name,
                        }
                    }
                ]
            },
        )
    )
    return int(res["replies"][0]["duplicateSheet"]["properties"]["sheetId"])


# ────────────────────────────────────────────────────────────
# 跨年度：上一期在上一年度的檔案
# ────────────────────────────────────────────────────────────

def year_file_id(configured_id: str, ym: str, drive=None) -> str:
    """設定檔的試算表 ID 換成 ym 所屬年度的同一份檔案（同年度直接回傳）。"""
    try:
        return file_for_year(drive or get_drive_service(), configured_id, int(ym[:4]))
    except FileNotFoundError:
        raise
    except Exception as exc:  # 讀不到檔案資訊（權限等）時維持原本行為
        log(f"跨年度檔案判斷略過：{exc}")
        return configured_id


def resolve_year_files(configured_id: str, target_ym: str, prev_ym: str) -> tuple[str, str]:
    """回傳 (本期檔案 ID, 上一期檔案 ID)。202701 的上一期 202612 在 2026 年度檔案。"""
    drive = get_drive_service()
    return year_file_id(configured_id, target_ym, drive), year_file_id(configured_id, prev_ym, drive)


def ensure_source_sheet(
    sheets,
    source_spreadsheet_id: str,
    target_spreadsheet_id: str,
    sheet_name: str,
    props_list: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """本期檔案沒有上一期工作表時，從上一年度檔案複製過來（內容轉為值，避免跨檔公式失效）。"""
    if source_spreadsheet_id == target_spreadsheet_id or find_sheet_props(props_list, sheet_name):
        return props_list
    source_props = find_sheet_props(get_sheet_props_list(sheets, source_spreadsheet_id), sheet_name)
    if not source_props:
        raise RuntimeError(f"上一年度檔案找不到來源工作表：{sheet_name}")
    copied = execute_with_retry(
        sheets.spreadsheets().sheets().copyTo(
            spreadsheetId=source_spreadsheet_id,
            sheetId=source_props["sheetId"],
            body={"destinationSpreadsheetId": target_spreadsheet_id},
        )
    )
    execute_with_retry(
        sheets.spreadsheets().batchUpdate(
            spreadsheetId=target_spreadsheet_id,
            body={"requests": [{"updateSheetProperties": {
                "properties": {"sheetId": copied["sheetId"], "title": sheet_name, "index": 0},
                "fields": "title,index",
            }}]},
        )
    )
    values = get_values(sheets, source_spreadsheet_id, f"'{sheet_name}'", value_render_option="UNFORMATTED_VALUE")
    if values:
        execute_with_retry(
            sheets.spreadsheets().values().update(
                spreadsheetId=target_spreadsheet_id,
                range=f"'{sheet_name}'!A1",
                valueInputOption="RAW",
                body={"values": values},
            )
        )
    log(f"跨年度：已從上一年度檔案複製 {sheet_name}")
    return get_sheet_props_list(sheets, target_spreadsheet_id)


def get_values(
    sheets,
    spreadsheet_id: str,
    range_name: str,
    value_render_option: str = "FORMATTED_VALUE",
) -> list[list[Any]]:
    res = execute_with_retry(
        sheets.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id,
            range=range_name,
            valueRenderOption=value_render_option,
        )
    )
    return res.get("values", [])


def append_values(sheets, spreadsheet_id: str, range_name: str, values: list[list[Any]]) -> None:
    if not values:
        return
    execute_with_retry(
        sheets.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id,
            range=range_name,
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body={"values": values},
        )
    )


def delete_rows(sheets, spreadsheet_id: str, sheet_id: int, row_numbers_1indexed: list[int]) -> None:
    """刪除多列（1-indexed），由下而上刪除以避免索引位移。"""
    if not row_numbers_1indexed:
        return

    requests = []
    for row_number in sorted(set(row_numbers_1indexed), reverse=True):
        requests.append(
            {
                "deleteDimension": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "ROWS",
                        "startIndex": row_number - 1,
                        "endIndex": row_number,
                    }
                }
            }
        )

    execute_with_retry(
        sheets.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": requests},
        )
    )


# ────────────────────────────────────────────────────────────
# 專員名冊
# ────────────────────────────────────────────────────────────

def process_leave_rows(
    sheets,
    spreadsheet_id: str,
    roster_sheet_id: int,
    roster_sheet_name: str,
    leave_sheet_name: str,
) -> int:
    """把 F 欄（離職日）有值的列搬到離職名冊，並從專員名冊刪除。回傳搬移筆數。"""
    values = get_values(sheets, spreadsheet_id, f"'{roster_sheet_name}'!A{HEADER_ROWS + 1}:ZZ")

    if not values:
        return 0

    last_col = max((len(row) for row in values), default=0)
    rows_to_move: list[list[Any]] = []
    row_numbers_to_delete: list[int] = []

    for i, row in enumerate(values):
        f_value = row[5] if len(row) > 5 else ""
        if str(f_value).strip() != "":
            padded_row = row + [""] * (last_col - len(row))
            rows_to_move.append(padded_row)
            row_numbers_to_delete.append(HEADER_ROWS + 1 + i)

    if rows_to_move:
        append_values(sheets, spreadsheet_id, f"'{leave_sheet_name}'!A1", rows_to_move)

    delete_rows(sheets, spreadsheet_id, roster_sheet_id, row_numbers_to_delete)

    return len(rows_to_move)


def create_roster_sheet(area: str, target_ym: str, run_type: str = "手動") -> dict[str, Any]:
    validate_ym(target_ym)

    cfg = load_system_config(SYSTEM_NAME)
    prev_ym = get_previous_ym(target_ym)
    source_name = f"{prev_ym}{ROSTER_SHEET_SUFFIX}"
    new_name = f"{target_ym}{ROSTER_SHEET_SUFFIX}"
    spreadsheet_id = get_spreadsheet_id(cfg, "roster", area)

    status = "失敗"
    message = ""

    try:
        spreadsheet_id, source_spreadsheet_id = resolve_year_files(spreadsheet_id, target_ym, prev_ym)
        sheets = get_sheets_service()
        props_list = get_sheet_props_list(sheets, spreadsheet_id)
        props_list = ensure_source_sheet(
            sheets, source_spreadsheet_id, spreadsheet_id, source_name, props_list
        )

        source_props = find_sheet_props(props_list, source_name)
        if not source_props:
            raise RuntimeError(f"找不到來源工作表：{source_name}")

        if find_sheet_props(props_list, new_name):
            raise RuntimeError(f"目標工作表已存在：{new_name}")

        leave_props = find_sheet_props(props_list, LEAVE_SHEET_NAME)
        if not leave_props:
            raise RuntimeError(f"找不到工作表：{LEAVE_SHEET_NAME}")

        new_sheet_id = duplicate_sheet(
            sheets, spreadsheet_id, source_props["sheetId"], new_name, source_props["index"]
        )

        moved_count = process_leave_rows(sheets, spreadsheet_id, new_sheet_id, new_name, LEAVE_SHEET_NAME)

        status = "成功"
        message = f"{source_name} → {new_name}｜已處理離職名冊（{moved_count} 筆）並移到前月左方"
        log(f"完成專員名冊：{message}")

        return {"area": area, "source": source_name, "new": new_name, "moved": moved_count}

    except Exception as exc:
        status = "失敗"
        message = str(exc)
        log(f"新增專員名冊失敗：{message}")
        raise

    finally:
        write_target_log(
            target_spreadsheet_id=spreadsheet_id,
            system_name=SYSTEM_NAME,
            function_name="新增專員名冊",
            run_type=run_type,
            area=area,
            date=target_ym,
            target_location=new_name,
            source_file=source_name,
            status=status,
            message=message,
        )


# ────────────────────────────────────────────────────────────
# 調薪資料
# ────────────────────────────────────────────────────────────

def get_raise_last_row_by_column_b(sheets, spreadsheet_id: str, sheet_name: str) -> int:
    values = get_values(sheets, spreadsheet_id, f"'{sheet_name}'!B3:B")
    for i, row in enumerate(values):
        cell = row[0] if row else ""
        if str(cell).strip() == "":
            return i + 2
    return len(values) + 2


def clear_raise_input_area(sheets, spreadsheet_id: str, sheet_name: str) -> None:
    clear_range(sheets, spreadsheet_id, f"'{sheet_name}'!B3:H")


def update_raise_core_formulas(
    sheets,
    spreadsheet_id: str,
    sheet_name: str,
    target_ym: str,
    prev_ym: str,
    roster_spreadsheet_id: str,
) -> None:
    b_formula = (
        f'=IMPORTRANGE("{roster_spreadsheet_id}","'
        f"{target_ym}{ROSTER_SHEET_SUFFIX}!B2:H{RAISE_IMPORT_MAX_ROW}\")"
    )
    write_values(sheets, spreadsheet_id, f"'{sheet_name}'!B3", [[b_formula]])

    last_row = get_raise_last_row_by_column_b(sheets, spreadsheet_id, sheet_name)
    if last_row < 3:
        return

    k_formulas = [
        [f"=IFNA(VLOOKUP($B{row},'{prev_ym}{RAISE_SHEET_SUFFIX}'!$B:$T,11,false),280)"]
        for row in range(3, last_row + 1)
    ]
    write_values(sheets, spreadsheet_id, f"'{sheet_name}'!K3:K{last_row}", k_formulas)


def raise_hours_formula(row: int, roster_spreadsheet_id: str, ym: str) -> str:
    """N 欄排班時數：期別年度的名冊檔「{YYYY}排班統計表」，欄位＝月份＋2（B:Z 中 D 欄是 1 月）。

    - 一律轉成數字：文字「0」、空白、找不到人（#N/A）都變成數字 0
      （文字跟數字比大小時文字永遠比較大，O 欄才會誤判成 4560）
    - IMPORTRANGE 尚未授權（#REF!）等其他錯誤照樣顯示，才不會整欄默默變 0
    """
    year, month = int(ym[:4]), int(ym[4:6])
    sheet = SCHEDULE_STATS_SHEET.format(year=year)
    lookup = (
        f'VLOOKUP($B{row},IMPORTRANGE("{roster_spreadsheet_id}","{sheet}!$B:$Z"),{month + 2},FALSE)'
    )
    return f'=LET(h,IFNA({lookup},0),IF(ISERROR(h),h,IFERROR(VALUE(h&""),0)))'


def harden_hours_compare(formula: Any) -> Any:
    """N3>=190 → N(N3)>=190（可重複執行，不會包兩層）。非公式原樣回傳。"""
    if not isinstance(formula, str) or not formula.startswith("="):
        return formula
    return _HOURS_COMPARE_PATTERN.sub(lambda m: f"N({m.group(1)})", formula)


def direct_self_refs(formula: Any, own_spreadsheet_id: str) -> Any:
    """IMPORTRANGE 抓同一份檔案的分頁 → 直接參照（例：I/J 場次和時數），換年不用再改 ID。"""
    if not isinstance(formula, str) or not formula.startswith("=") or not own_spreadsheet_id:
        return formula
    pattern = re.compile(
        r'IMPORTRANGE\(\s*"' + re.escape(own_spreadsheet_id) + r'"\s*,\s*"\'?([^"!\']+)\'?!([^"]+)"\s*\)',
        re.IGNORECASE,
    )
    return pattern.sub(lambda m: f"'{m.group(1)}'!{m.group(2)}", formula)


def replace_file_ids(formula: Any, id_map: dict[str, str]) -> Any:
    if not isinstance(formula, str) or not formula.startswith("="):
        return formula
    for old, new in id_map.items():
        if old and new and old != new:
            formula = formula.replace(old, new)
    return formula


def update_raise_hours_column(
    sheets,
    spreadsheet_id: str,
    sheet_name: str,
    target_ym: str,
    roster_spreadsheet_id: str,
    target_col_letter: str = RAISE_FORMULA_COL_LETTER,
) -> int:
    """依期別重建 N 欄公式（不再沿用上期公式 +1，跨年才會換到新年度名冊、欄位回到 1 月）。"""
    end_row = get_raise_last_row_by_column_b(sheets, spreadsheet_id, sheet_name)
    if end_row < 3:
        return 0
    formulas = [[raise_hours_formula(row, roster_spreadsheet_id, target_ym)] for row in range(3, end_row + 1)]
    write_values(
        sheets, spreadsheet_id, f"'{sheet_name}'!{target_col_letter}3:{target_col_letter}{end_row}", formulas
    )
    return end_row


def fix_raise_dependent_formulas(
    sheets,
    spreadsheet_id: str,
    sheet_name: str,
    end_row: int,
    id_map: dict[str, str] | None = None,
) -> int:
    """O:AF 的 N 欄比較改成 N(N3)；A:AF 公式中上一年度檔案 ID 換成本年度，
    IMPORTRANGE 抓本檔分頁改直接參照。只寫有變動的格子。"""
    if end_row < 3:
        return 0
    rng = f"'{sheet_name}'!A3:{RAISE_HOURS_DEPENDENT_END}{end_row}"
    rows = get_values(sheets, spreadsheet_id, rng, value_render_option="FORMULA")
    first_dep = _col_index(RAISE_HOURS_DEPENDENT_START)
    last_dep = _col_index(RAISE_HOURS_DEPENDENT_END)

    data = []
    for r_offset, row in enumerate(rows):
        for c, original in enumerate(row):
            if c == _col_index(RAISE_FORMULA_COL_LETTER):
                continue  # N 欄剛重建過
            new = direct_self_refs(replace_file_ids(original, id_map or {}), spreadsheet_id)
            if first_dep <= c <= last_dep:
                new = harden_hours_compare(new)
            if new != original:
                data.append({
                    "range": f"'{sheet_name}'!{_col_letter(c)}{r_offset + 3}",
                    "values": [[new]],
                })

    for i in range(0, len(data), 500):
        execute_with_retry(
            sheets.spreadsheets().values().batchUpdate(
                spreadsheetId=spreadsheet_id,
                body={"valueInputOption": "USER_ENTERED", "data": data[i:i + 500]},
            )
        )
    return len(data)


def _col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch.upper()) - 64
    return n - 1


def _col_letter(index: int) -> str:
    index += 1
    out = ""
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def create_raise_sheet(area: str, target_ym: str, run_type: str = "手動") -> dict[str, Any]:
    validate_ym(target_ym)

    cfg = load_system_config(SYSTEM_NAME)
    prev_ym = get_previous_ym(target_ym)
    source_name = f"{prev_ym}{RAISE_SHEET_SUFFIX}"
    new_name = f"{target_ym}{RAISE_SHEET_SUFFIX}"

    salary_spreadsheet_id = get_spreadsheet_id(cfg, "salary", area)
    roster_spreadsheet_id = get_spreadsheet_id(cfg, "roster", area)

    status = "失敗"
    message = ""

    try:
        salary_spreadsheet_id, source_spreadsheet_id = resolve_year_files(
            salary_spreadsheet_id, target_ym, prev_ym
        )
        prev_roster_spreadsheet_id = year_file_id(roster_spreadsheet_id, prev_ym)
        roster_spreadsheet_id = year_file_id(roster_spreadsheet_id, target_ym)
        sheets = get_sheets_service()
        props_list = get_sheet_props_list(sheets, salary_spreadsheet_id)
        props_list = ensure_source_sheet(
            sheets, source_spreadsheet_id, salary_spreadsheet_id, source_name, props_list
        )

        source_props = find_sheet_props(props_list, source_name)
        if not source_props:
            raise RuntimeError(f"找不到來源工作表：{source_name}")

        if find_sheet_props(props_list, new_name):
            raise RuntimeError(f"目標工作表已存在：{new_name}")

        duplicate_sheet(sheets, salary_spreadsheet_id, source_props["sheetId"], new_name, source_props["index"])

        clear_raise_input_area(sheets, salary_spreadsheet_id, new_name)
        update_raise_core_formulas(
            sheets, salary_spreadsheet_id, new_name, target_ym, prev_ym, roster_spreadsheet_id
        )
        end_row = update_raise_hours_column(
            sheets, salary_spreadsheet_id, new_name, target_ym, roster_spreadsheet_id
        )
        # 跨年度：上期工作表的公式還指著上一年度的薪資檔／名冊檔（例：I/J 場次和時數）
        id_map = {
            source_spreadsheet_id: salary_spreadsheet_id,
            prev_roster_spreadsheet_id: roster_spreadsheet_id,
        }
        changed = fix_raise_dependent_formulas(sheets, salary_spreadsheet_id, new_name, end_row, id_map)
        cleanup_note = apply_cleanup_settings(sheets, salary_spreadsheet_id, new_name, area, target_ym, end_row)

        status = "成功"
        message = (
            f"{source_name} → {new_name}｜已清空 B3:H、更新 B3/K欄/N欄"
            f"（{target_ym[:4]}排班統計表 第{int(target_ym[4:]) + 2}欄）、修正 {changed} 格公式、移至前月左方｜{cleanup_note}"
        )
        log(f"完成調薪資料：{message}")

        return {"area": area, "source": source_name, "new": new_name}

    except Exception as exc:
        status = "失敗"
        message = str(exc)
        log(f"新增調薪資料失敗：{message}")
        raise

    finally:
        write_target_log(
            target_spreadsheet_id=salary_spreadsheet_id,
            system_name=SYSTEM_NAME,
            function_name="新增調薪資料",
            run_type=run_type,
            area=area,
            date=target_ym,
            target_location=new_name,
            source_file=source_name,
            status=status,
            message=message,
        )


def apply_cleanup_settings(sheets, spreadsheet_id: str, sheet_name: str, area: str, ym: str, end_row: int) -> str:
    """套用主控表「大掃除津貼設定」「時數津貼級距」到 O、AA:AF；讀不到設定不影響建表。"""
    try:
        from tools.field_management import cleanup_allowance as ca
        result = ca.apply_to_sheet(sheets, spreadsheet_id, sheet_name, area, ym, end_row)
        return ca.describe(result)
    except Exception as exc:
        log(f"⚠️ 大掃除津貼設定未套用：{exc}")
        return f"大掃除津貼設定未套用（{exc}）"


def repair_raise_sheet(area: str, ym: str, run_type: str = "手動") -> dict[str, Any]:
    """已建立的調薪資料重新套用 N 欄公式與 N(N3) 比較（修正 N 為文字 0 時 O 欄帶出 4560）。"""
    validate_ym(ym)
    cfg = load_system_config(SYSTEM_NAME)
    sheet_name = f"{ym}{RAISE_SHEET_SUFFIX}"
    salary_spreadsheet_id = year_file_id(get_spreadsheet_id(cfg, "salary", area), ym)
    roster_spreadsheet_id = year_file_id(get_spreadsheet_id(cfg, "roster", area), ym)
    sheets = get_sheets_service()
    if not find_sheet_props(get_sheet_props_list(sheets, salary_spreadsheet_id), sheet_name):
        raise RuntimeError(f"找不到工作表：{sheet_name}")
    end_row = update_raise_hours_column(sheets, salary_spreadsheet_id, sheet_name, ym, roster_spreadsheet_id)
    changed = fix_raise_dependent_formulas(sheets, salary_spreadsheet_id, sheet_name, end_row)
    cleanup_note = apply_cleanup_settings(sheets, salary_spreadsheet_id, sheet_name, area, ym, end_row)
    message = f"重建 N3:N{end_row}、修正 {changed} 格公式｜{cleanup_note}"
    log(f"修正調薪資料：{sheet_name}｜{message}")
    write_target_log(
        target_spreadsheet_id=salary_spreadsheet_id, system_name=SYSTEM_NAME,
        function_name="修正調薪資料", run_type=run_type, area=area, date=ym,
        target_location=sheet_name, source_file=sheet_name, status="成功", message=message,
    )
    return {"area": area, "sheet": sheet_name, "rows": max(0, end_row - 2), "changed": changed,
            "cleanup": cleanup_note}


def convert_raise_sheet_to_values(area: str, ym: str, run_type: str = "手動") -> dict[str, Any]:
    validate_ym(ym)

    cfg = load_system_config(SYSTEM_NAME)
    salary_spreadsheet_id = get_spreadsheet_id(cfg, "salary", area)
    sheet_name = f"{ym}{RAISE_SHEET_SUFFIX}"

    status = "失敗"
    message = ""
    end_row = 0

    try:
        salary_spreadsheet_id = year_file_id(salary_spreadsheet_id, ym)
        sheets = get_sheets_service()
        props_list = get_sheet_props_list(sheets, salary_spreadsheet_id)
        if not find_sheet_props(props_list, sheet_name):
            raise RuntimeError(f"找不到工作表：{sheet_name}")

        col_a = get_values(sheets, salary_spreadsheet_id, f"'{sheet_name}'!A:A")
        end_row = 0
        for i, row in enumerate(col_a):
            value = str(row[0]).strip() if row else ""
            if value != "":
                end_row = i + 1

        if end_row < 3:
            message = "A3 以下沒有可轉為值的資料"
            status = "成功"
            log(f"調薪工作表轉為值：{message}（{sheet_name}）")
            return {"area": area, "sheet": sheet_name, "converted_rows": 0}

        range_name = f"'{sheet_name}'!A3:{RAISE_VALUE_END_COL_LETTER}{end_row}"
        values = get_values(sheets, salary_spreadsheet_id, range_name, value_render_option="UNFORMATTED_VALUE")

        execute_with_retry(
            sheets.spreadsheets().values().update(
                spreadsheetId=salary_spreadsheet_id,
                range=range_name,
                valueInputOption="RAW",
                body={"values": values},
            )
        )

        status = "成功"
        message = f"A3:{RAISE_VALUE_END_COL_LETTER}{end_row} 轉為值"
        log(f"完成調薪工作表轉為值：{sheet_name} / {message}")

        return {"area": area, "sheet": sheet_name, "converted_rows": max(0, end_row - 2)}

    except Exception as exc:
        status = "失敗"
        message = str(exc)
        log(f"調薪工作表轉為值失敗：{message}")
        raise

    finally:
        write_target_log(
            target_spreadsheet_id=salary_spreadsheet_id,
            system_name=SYSTEM_NAME,
            function_name="調薪工作表轉為值",
            run_type=run_type,
            area=area,
            date=ym,
            target_location=f"{sheet_name}!A3:{RAISE_VALUE_END_COL_LETTER}{end_row}",
            source_file=sheet_name,
            status=status,
            message=message,
        )


# ────────────────────────────────────────────────────────────
# CLI（手動測試用；主要介面在 toolapp.py 主控台）
# ────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="外場排程系統：新增名冊及調薪")
    parser.add_argument(
        "--action",
        required=True,
        choices=["create-roster", "create-raise", "convert-raise", "repair-raise"],
    )
    parser.add_argument("--area", required=True, choices=["台北", "台中"])
    parser.add_argument("--ym", required=True, help="期別，格式：YYYYMM")
    parser.add_argument("--run-type", default="手動")
    args = parser.parse_args()

    if args.action == "create-roster":
        result = create_roster_sheet(args.area, args.ym, args.run_type)
    elif args.action == "create-raise":
        result = create_raise_sheet(args.area, args.ym, args.run_type)
    elif args.action == "repair-raise":
        result = repair_raise_sheet(args.area, args.ym, args.run_type)
    else:
        result = convert_raise_sheet_to_values(args.area, args.ym, args.run_type)

    log(f"執行結果：{result}")


if __name__ == "__main__":
    main()
