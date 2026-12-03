"""各區固定費用匯款：由行銷費用總表產生台北／分店富邦分錄。

更新紀錄：
  2026-11-09 Jenny：
    - 盤點（lenient）：第74列沒有匯款日期時，41～71 列有值（≠0）的都列入，第72列沒金額或明細合計
      與第72列不符也照列（標 mismatch 提醒）；有勾選科目執行時依勾選列重算金額。沒勾選的整批執行維持原本嚴格檢查。
    - 台中富邦匯給台北完成後，逐科目記一列到請款記錄／台中（已付款＋付款日期，收款對象檸檬台北）：
      D＝富邦更新 I 欄（科目）、E＝富邦更新 L 欄（分類標籤）、F＝台中富邦更新該列金額。
    - sync_revenue_row()：「現金缺口試算」總營收有數字、且日期是該期別月份時，寫進行銷費用總表
      「YYYY總表」該月各區第30列（各區營業額）。
"""
from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Callable

from googleapiclient.errors import HttpError

from tools.common.config_loader import get_sheets_service
from tools.finance_management.execution_log import log_execution
from tools.finance_management.statement_registry import (
    resolve_marketing_expense_location,
    resolve_statement_location,
)

TOOL_NAME = "各區固定費用匯款"
AREAS = ("台中", "桃園", "新竹", "高雄", "學院")
# 2026-11 Jenny：高雄、學院不看行銷費用總表，固定匯給台北（台北內勤薪資的減項）。
# 2026-12-02 Jenny：每雙月記錄上月＋當月（見 fixed_amount_plan）。
# (金額, 科目, 是否寫地區富邦更新)：2026-11-05 Jenny：高雄不跑富邦更新、學院沒有財報 → 都只記台北。
FIXED_AMOUNT_AREAS: dict[str, tuple[int, str, bool]] = {
    "高雄": (40000, "內勤薪資", False),
    "學院": (47911, "內勤薪資", False),
}
MARKETING_AREAS = tuple(a for a in AREAS if a not in FIXED_AMOUNT_AREAS)
# 2026-11-05 Jenny：學院自己轉帳給台北（不經我們的富邦匯款、不需要學院帳號），
# 台北只記入帳分錄，47911 拆成四個科目（說明欄不加地區）。
SELF_REMIT_AREAS = ("學院",)
ACADEMY_ITEMS: tuple[tuple[str, int], ...] = (
    ("內勤薪資", 38376),
    ("內勤勞保費", 4611),
    ("內勤健保費", 2518),
    ("內勤退休金", 2406),
)
TAOYUAN_SOURCE_AREAS = ("桃園", "家電")
REPORT_AREA_NAMES = {"家電": "桃園"}


def _cell(row: list[object], col: int) -> object:
    return row[col - 1] if col - 1 < len(row) else ""


def _amount(value: object) -> int:
    if value in (None, "") or isinstance(value, bool):
        return 0
    text = str(value).replace(",", "").replace("NT$", "").strip()
    if not text or text in ("-", "—"):
        return 0
    try:
        return int(Decimal(text).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except InvalidOperation as exc:
        raise RuntimeError(f"固定費用金額不是數字：{value}") from exc


def _normalize_month(value: object) -> str | None:
    match = re.search(r"(20\d{2})[./-]?(1[0-2]|0?[1-9])(?!\d)", str(value or "").strip())
    return f"{match.group(1)}{int(match.group(2)):02d}" if match else None


def _find_source_column(values: list[list[object]], period: str, area: str) -> int:
    active_month = None
    width = max((len(row) for row in values[:2]), default=0)
    for col in range(1, width + 1):
        active_month = _normalize_month(_cell(values[0], col)) or active_month
        if active_month == period and str(_cell(values[1], col) or "").strip() == area:
            return col
    raise RuntimeError(f"行銷費用來源找不到 {period[:4]}.{period[4:]}／{area} 的交叉欄")


def _account(source: str, *, taipei: bool) -> str:
    if source == "2%":
        return "分店收入2%" if taipei else "分店支出2%"
    return source


def _label_subject(source: str) -> str:
    return "google代理商服務費" if source == "google服務費" else source


def _posting(source: str, amount: int, *, taipei: bool) -> tuple[int, int]:
    if source == "2%":
        return (0, amount) if taipei else (amount, 0)
    if source == "稅捐":
        return (amount, 0) if taipei else (-amount, 0)
    return (-amount, 0) if taipei else (amount, 0)


def _make_plan(
    period: str,
    area: str,
    total: int,
    transfer_mark: str,
    source_items: list[tuple[int, str, int]],
    source_areas: list[str],
    lenient: bool = False,
) -> dict[str, object]:
    if not source_items:
        raise RuntimeError(f"{period[:4]}.{period[4:]}／{area} 第72列有金額但找不到固定費用明細")

    period_label = f"{period[:4]}.{period[4:]}"
    taipei_rows, area_rows = [], []
    for _row_number, source, amount in source_items:
        output_subject = _label_subject(source)
        label = f"{period_label}-{output_subject}-{area}"
        for is_taipei, target in ((True, taipei_rows), (False, area_rows)):
            e_value, f_value = _posting(source, amount, taipei=is_taipei)
            account = _account(source, taipei=is_taipei)
            if account == "google服務費":
                account = "google代理商服務費"
            target.append([False, "", "", "", e_value or "", f_value or "", "", "", account, "", "", label])

    signed_total = sum(int(row[5] or 0) - int(row[4] or 0) for row in taipei_rows)
    tolerance = max(2, len(taipei_rows))
    mismatch = ""
    if abs(signed_total - total) > tolerance:
        mismatch = f"{period_label}／{area} 固定費用明細 {signed_total:,} 與第72列 {total:,} 不符"
        if not lenient:
            raise RuntimeError(mismatch + "，未寫入")

    descriptions = [_label_subject(source) for _, source, _ in source_items if source != "2%"]
    memo = f"{period[:4]}/{period[4:]}" + "＋".join(descriptions)
    return {
        "period": period,
        "area": area,
        "report_area": REPORT_AREA_NAMES.get(area, area),
        "source_areas": source_areas,
        "total": total,
        "transfer_mark": transfer_mark,
        "eligible": bool(transfer_mark),
        "memo": memo,
        "items": [
            {"row_number": row_number, "subject": _label_subject(source), "amount": amount}
            for row_number, source, amount in source_items
        ],
        "taipei_rows": taipei_rows,
        "area_rows": area_rows,
        "mismatch": mismatch,
    }


def _build_plan(
    values: list[list[object]], period: str, area: str, *, require_ready: bool = True, lenient: bool = False
) -> dict[str, object] | None:
    """lenient（盤點／勾選執行）：41～71 列有值（≠0）的都列入，第72列沒金額或對不上也照列（標 mismatch）。"""
    col = _find_source_column(values, period, area)
    total = _amount(_cell(values[71], col)) if len(values) >= 72 else 0
    transfer_mark = str(_cell(values[73], col) or "").strip() if len(values) >= 74 else ""
    if total <= 0 and not lenient:
        return None

    source_items: list[tuple[int, str, int]] = []
    for row_number in range(41, 72):
        row = values[row_number - 1] if row_number <= len(values) else []
        source = str(_cell(row, 2) or "").strip()
        amount = _amount(_cell(row, col))
        if source and (amount != 0 if lenient else amount > 0):
            source_items.append((row_number, source, amount))
    if not source_items:
        if total <= 0:
            return None
        if not lenient:
            raise RuntimeError(f"{period[:4]}.{period[4:]}／{area} 第72列有金額但找不到固定費用明細")
        return None
    return _make_plan(period, area, total, transfer_mark, source_items, [area], lenient=lenient)


FIXED_AMOUNT_SKIP_DETAIL = "雙月記帳才記（上月＋當月）"


def _next_period(period: str) -> str:
    year, month = int(period[:4]), int(period[4:6])
    return f"{year + 1}01" if month == 12 else f"{year}{month + 1:02d}"


def fixed_amount_plan(period: str, area: str) -> dict[str, object] | None:
    """高雄／學院：固定金額匯給台北。台北富邦更新 E 欄記 −金額（內勤薪資減項）；
    高雄不跑富邦更新、學院沒有財報，都不記地區分錄。
    period＝費用期別（記帳月份的上個月，同台中／桃園／新竹讀行銷費用總表的那欄）。
    2026-12-02 Jenny：每雙月記帳時記上月＋當月兩個月（記帳 202612 → period 202611 → 記 2026.11、2026.12）；
    記帳月份是單月（period 是雙月）不記，回傳 None。"""
    if int(period[4:6]) % 2 == 0:
        return None
    amount, subject, has_report = FIXED_AMOUNT_AREAS[area]
    months = (period, _next_period(period))
    items: list[tuple[str, int]] = []
    taipei_rows: list = []
    area_rows: list = []
    for month in months:
        ym = f"{month[:4]}.{month[4:]}"
        if area == "學院":
            for name, value in ACADEMY_ITEMS:
                items.append((f"{ym} {name}", value))
                taipei_rows.append([False, "", "", "", -value, "", "", "", name, "", "", f"{ym}-{name}"])
        else:
            label = f"{ym}-{subject}-{area}"
            items.append((f"{ym} {subject}", amount))
            taipei_rows.append([False, "", "", "", -amount, "", "", "", subject, "", "", label])
            if has_report:
                area_rows.append([False, "", "", "", amount, "", "", "", subject, "", "", label])
    first = months[0]
    return {
        "period": period,
        "area": area,
        "report_area": area if has_report else "",
        "source_areas": [area],
        "total": sum(value for _name, value in items),
        "transfer_mark": "",
        "eligible": True,
        "fixed_amount": True,
        "self_remit": area in SELF_REMIT_AREAS,
        "memo": f"{first[:4]}/{first[4:]}＋{months[1][4:]}{subject}",
        "items": [{"row_number": 0, "subject": name, "amount": value} for name, value in items],
        "taipei_rows": taipei_rows,
        "area_rows": area_rows,
    }


def _build_target_plan(values: list[list[object]], period: str, area: str,
                       lenient: bool = False) -> dict[str, object] | None:
    """桃園固定費用合併桃園與家電欄位，其餘地區維持單一來源；高雄／學院是固定金額。"""
    area = "桃園" if area == "家電" else area
    if area in FIXED_AMOUNT_AREAS:
        return fixed_amount_plan(period, area)
    if area != "桃園":
        return _build_plan(values, period, area, require_ready=False, lenient=lenient)

    parts = [
        plan
        for source_area in TAOYUAN_SOURCE_AREAS
        if (plan := _build_plan(values, period, source_area, require_ready=False, lenient=lenient))
    ]
    if not parts:
        return None
    marks = [
        f"{plan['area']}:{plan['transfer_mark']}"
        for plan in parts
        if str(plan.get("transfer_mark") or "").strip()
    ]
    items = [dict(item, source_area=plan["area"]) for plan in parts for item in plan["items"]]
    descriptions = [str(item["subject"]) for item in items if item["subject"] != "2%"]
    return {
        "period": period,
        "area": "桃園",
        "report_area": "桃園",
        "source_areas": list(TAOYUAN_SOURCE_AREAS),
        "total": sum(int(plan["total"]) for plan in parts),
        "transfer_mark": "；".join(marks),
        "eligible": bool(marks),
        "memo": f"{period[:4]}/{period[4:]}" + "＋".join(descriptions),
        "items": items,
        "taipei_rows": [row for plan in parts for row in plan["taipei_rows"]],
        "area_rows": [row for plan in parts for row in plan["area_rows"]],
        "mismatch": "；".join(str(plan.get("mismatch") or "") for plan in parts if plan.get("mismatch")),
    }


def select_plan_rows(
    plan: dict[str, object], row_numbers: set[int] | list[int] | tuple[int, ...]
) -> dict[str, object]:
    """只保留使用者勾選的來源列，並以分錄正負號重算實際匯款金額。固定金額地區不分科目，原樣回傳。"""
    if plan.get("fixed_amount"):
        return plan
    selected = {int(row) for row in row_numbers}
    indexes = [
        index
        for index, item in enumerate(plan["items"])
        if int(item["row_number"]) in selected
    ]
    if not indexes:
        raise ValueError("請至少勾選一個固定費用科目")

    result = dict(plan)
    result["items"] = [plan["items"][index] for index in indexes]
    result["taipei_rows"] = [plan["taipei_rows"][index] for index in indexes]
    result["area_rows"] = [plan["area_rows"][index] for index in indexes]
    selected_total = sum(
        int(row[5] or 0) - int(row[4] or 0) for row in result["taipei_rows"]
    )
    if selected_total <= 0:
        raise ValueError("勾選科目計算後的匯款金額必須大於 0")
    result["total"] = selected_total
    descriptions = [
        str(item["subject"])
        for item in result["items"]
        if item["subject"] != "2%"
    ]
    result["memo"] = f"{str(plan['memo'])[:7]}" + "＋".join(descriptions)
    return result


def require_fubon_not_transferred(
    plan: dict[str, object], period: str, area: str
) -> None:
    """富邦任務建立前確認第 74 列仍空白，避免重複匯款。"""
    transfer_mark = str(plan.get("transfer_mark") or "").strip()
    if transfer_mark:
        raise ValueError(
            f"{period}／{area} 第74列已有匯款記錄 {transfer_mark}，為避免重複匯款已停止"
        )


def _read_values(spreadsheet_id: str, title: str, range_a1: str) -> list[list[object]]:
    service = get_sheets_service()
    result = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range=f"'{title}'!{range_a1}",
        valueRenderOption="FORMATTED_VALUE",
        dateTimeRenderOption="FORMATTED_STRING",
    ).execute()
    return result.get("values", [])


def _marketing_source_location(period: str | None = None) -> tuple[str, str]:
    """固定由 Jenny's Lemonhometools「財報設定」取得來源檔案及分頁；
    分頁用期別所屬年度的「{YYYY}總表」（1 月處理 12 月仍讀去年總表）。"""
    year = int(period[:4]) if period and str(period)[:4].isdigit() else None
    return resolve_marketing_expense_location("台北", year=year)


def _marketing_values(period: str, targets: list[str]) -> list[list[object]]:
    """只有要跑行銷費用總表的地區（台中／桃園／新竹）才讀來源總表。"""
    if not any(t in MARKETING_AREAS for t in targets):
        return []
    marketing_id, marketing_title = _marketing_source_location(period)
    return _read_values(marketing_id, marketing_title, "A1:ZZ74")


def _column_letter(column: int) -> str:
    letters = ""
    while column:
        column, remainder = divmod(column - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def write_transfer_date(period: str, area: str, payment_date: str) -> str:
    """把富邦實際匯款日期寫回來源總表該月／該地區的第 74 列。"""
    spreadsheet_id, title = _marketing_source_location(period)
    values = _read_values(spreadsheet_id, title, "A1:ZZ74")
    source_areas = TAOYUAN_SOURCE_AREAS if area in ("桃園", "家電") else (area,)
    cells = [
        f"{_column_letter(_find_source_column(values, period, source_area))}74"
        for source_area in source_areas
    ]
    def update(service) -> None:
        for cell in cells:
            service.spreadsheets().values().update(
                spreadsheetId=spreadsheet_id,
                range=f"'{title}'!{cell}",
                valueInputOption="USER_ENTERED",
                body={"values": [[payment_date]]},
            ).execute()

    try:
        update(get_sheets_service())
    except HttpError as exc:
        if getattr(exc.resp, "status", None) != 403:
            raise
        # 行銷費用總表可能只授權 Jenny、未分享給服務帳號；改用既有 OAuth。
        from services.google_auth import get_sheets_service as get_oauth_sheets_service

        update(get_oauth_sheets_service())
    return "、".join(cells)


REQUEST_AREAS = ("台中",)  # 富邦匯給台北後要記請款記錄的地區
REQUEST_PAYEE = "檸檬台北"


def request_rows_for_plan(plan: dict[str, object], paid_on: str, now_text: str) -> list[list[object]]:
    """請款記錄 A:I：已付款／付款日期／建立時間／D＝I 欄科目／E＝L 欄標籤／F＝金額／G／H＝檸檬台北／I。"""
    return [["已付款", paid_on, now_text, row[8], row[11], int(row[4] or 0) - int(row[5] or 0), "", REQUEST_PAYEE, ""]
            for row in plan.get("area_rows") or []]


def write_request_rows(plan: dict[str, object], paid_on: str) -> int:
    """台中富邦匯款完成後寫請款記錄／台中（同費用說明已有的略過）。回傳新增筆數。"""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from tools.finance_management.fixed_expense_batch import REQUEST_SHEET_RANGE, _existing, already_submitted

    area = str(plan["area"])
    if area not in REQUEST_AREAS:
        return 0
    service = get_sheets_service()
    spreadsheet_id, sheet_title, existing = _existing(service, area)
    now_text = datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y/%m/%d %H:%M:%S")
    rows = [r for r in request_rows_for_plan(plan, paid_on, now_text) if not already_submitted(existing, str(r[4]))]
    if rows:
        service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id, range=f"'{sheet_title}'!{REQUEST_SHEET_RANGE}",
            valueInputOption="USER_ENTERED", insertDataOption="INSERT_ROWS", body={"values": rows},
        ).execute()
    log_execution(TOOL_NAME, area, "成功", f"{plan['period']} 富邦匯給台北 {paid_on}｜請款記錄新增 {len(rows)} 筆")
    return len(rows)


REVENUE_ROW = 30  # 行銷費用總表「服務基礎 Total」＝各區營業額
REVENUE_AREAS = ("台北", "桃園", "新竹", "台中", "高雄")  # 現金缺口試算有的地區（家電沒有）


def cash_gap_revenue(period: str) -> dict[str, int]:
    """「現金缺口試算」第2列日期是該期別月份時，回傳各區「總營收」有數字的 {地區: 金額}；否則 {}。"""
    from tools.common.config_loader import get_master_spreadsheet_id
    from tools.finance_management.cash_gap import CASH_GAP_SHEET_NAME

    values = get_sheets_service().spreadsheets().values().get(
        spreadsheetId=get_master_spreadsheet_id(), range=f"'{CASH_GAP_SHEET_NAME}'!A1:H20",
        valueRenderOption="UNFORMATTED_VALUE", dateTimeRenderOption="FORMATTED_STRING",
    ).execute().get("values", [])
    return parse_cash_gap_revenue(values, period)


def parse_cash_gap_revenue(values: list[list[object]], period: str) -> dict[str, int]:
    if len(values) < 3:
        return {}
    header = [str(v).strip() for v in values[0]]
    dates = values[1]
    revenue = next((row for row in values[2:] if row and str(row[0]).strip() == "總營收"), [])
    result = {}
    for area in REVENUE_AREAS:
        if area not in header:
            continue
        col = header.index(area)
        date_text = str(dates[col] if col < len(dates) else "").strip().replace("-", "/")
        if _normalize_month(date_text) != period:
            continue
        value = revenue[col] if col < len(revenue) else ""
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            result[area] = int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return result


def sync_revenue_row(period: str, log: Callable[[str], None] | None = None) -> dict[str, int]:
    """現金缺口試算「總營收」有數字時，寫進行銷費用總表「YYYY總表」該月各區第30列。回傳寫入的 {地區: 金額}。"""
    revenue = cash_gap_revenue(period)
    if not revenue:
        if log:
            log(f"現金缺口試算沒有 {period[:4]}.{period[4:]} 的總營收，第30列不更新")
        return {}
    spreadsheet_id, title = _marketing_source_location(period)
    values = _read_values(spreadsheet_id, title, "A1:ZZ2")
    data = [{"range": f"'{title}'!{_column_letter(_find_source_column(values, period, area))}{REVENUE_ROW}",
             "values": [[amount]]} for area, amount in revenue.items()]

    def update(service) -> None:
        service.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id, body={"valueInputOption": "USER_ENTERED", "data": data}).execute()

    try:
        update(get_sheets_service())
    except HttpError as exc:
        if getattr(exc.resp, "status", None) != 403:
            raise
        from services.google_auth import get_sheets_service as get_oauth_sheets_service

        update(get_oauth_sheets_service())
    if log:
        log("行銷費用總表第30列（營業額）已更新：" + "、".join(f"{a} {v:,}" for a, v in revenue.items()))
    return revenue


def _sheet_properties(service, spreadsheet_id: str, title: str) -> dict[str, object]:
    metadata = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id, fields="sheets.properties"
    ).execute()
    for sheet in metadata.get("sheets", []):
        props = sheet.get("properties", {})
        if props.get("title") == title:
            return props
    raise RuntimeError(f"試算表 {spreadsheet_id} 找不到分頁「{title}」")


def _sheet_id(service, spreadsheet_id: str, title: str) -> int:
    return int(_sheet_properties(service, spreadsheet_id, title)["sheetId"])


def _raw_fingerprint(row: list[object], *, tolerant: bool = False) -> tuple[str, str, int, int]:
    try:
        e_amount = _amount(_cell(row, 5))
        f_amount = _amount(_cell(row, 6))
    except RuntimeError:
        if not tolerant:
            raise
        return ("__非分錄列__", str(_cell(row, 5)), 0, 0)
    return (str(_cell(row, 9)).strip(), str(_cell(row, 12)).strip(), e_amount, f_amount)


def _fingerprint(row: list[object], *, tolerant: bool = False) -> tuple[str, str, int, int]:
    account, label, e_amount, f_amount = _raw_fingerprint(row, tolerant=tolerant)
    if account == "google服務費":
        account = "google代理商服務費"
    # 相容舊版錯把 2%／稅捐標成 google服務費的資料，讓重跑時原列就地修正。
    if account in ("分店收入2%", "分店支出2%"):
        label = label.replace("-google服務費", "-2%")
    elif account == "稅捐":
        label = label.replace("-google服務費", "-稅捐")
    else:
        label = label.replace("-google服務費", "-google代理商服務費")
    for area in ("台北", "台中", "桃園", "家電", "新竹", "高雄"):
        if label.endswith(area) and not label.endswith(f"-{area}"):
            label = f"{label[:-len(area)]}-{area}"
            break
    # 2026-12-02 Jenny：手動打的分錄寫法不同也要認得（Google／google、分店收入-2%、說明欄被截成「Google代理商服」）
    account = account.lower().replace("分店收入-2%", "分店收入2%").replace("分店支出-2%", "分店支出2%")
    label = label.lower().replace("代理商服務費", "代理商服")
    return account, label, e_amount, f_amount


def _fingerprints(rows: list[list[object]]) -> Counter:
    return Counter(
        _fingerprint(row, tolerant=True)
        for row in rows
        if str(_cell(row, 9)).strip() or str(_cell(row, 12)).strip()
    )


def _missing_statement_rows(existing: list[list[object]], planned: list[list[object]], location: str) -> list[list[object]]:
    if _manual_batch_rows(existing, planned):  # 已手動記帳：不補、不動
        return []
    have = _fingerprints(existing)
    missing: list[list[object]] = []
    for row in planned:
        key = next(iter(_fingerprints([row])))
        if have[key] > 0:
            have[key] -= 1
        else:
            missing.append(row)
    return missing


def _matching_statement_row_numbers(
    existing: list[list[object]], planned: list[list[object]]
) -> list[int]:
    """找出屬於本批分錄的實際列號；重複科目依預計出現次數限制。"""
    needed = _fingerprints(planned)
    matches: list[int] = []
    for row_number, row in enumerate(existing, start=1):
        key = _fingerprint(row, tolerant=True)
        if needed[key] > 0:
            matches.append(row_number)
            needed[key] -= 1
    return matches


def _reorder_statement_rows(
    spreadsheet_id: str,
    title: str,
    existing: list[list[object]],
    planned: list[list[object]],
) -> None:
    """把同一批分錄依預覽順序排列；桃園完整列完後才列家電。"""
    row_numbers = _matching_statement_row_numbers(existing, planned)
    if len(row_numbers) != len(planned):
        return
    # 2026-12-02 Jenny：只能重排程式自己寫的列（B～D、G、H、J、K 都空白）。7/31 新竹／桃園手動分錄有銀行資料，
    # 舊版把預覽順序整列（A:L）蓋上去，手動列的日期／摘要／餘額被清空、科目也錯位。
    if any(_has_bank_data(existing[n - 1]) for n in row_numbers):
        return
    current = [_raw_fingerprint(existing[row_number - 1], tolerant=True) for row_number in row_numbers]
    expected = [_raw_fingerprint(row) for row in planned]
    if current == expected:
        return
    get_sheets_service().spreadsheets().values().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={
            "valueInputOption": "USER_ENTERED",
            "data": [
                {"range": f"'{title}'!A{row_number}:L{row_number}", "values": [row]}
                for row_number, row in zip(row_numbers, planned)
            ],
        },
    ).execute()


def _has_bank_data(row: list[object]) -> bool:
    """銀行明細／手動分錄會有日期、時間、摘要、餘額、附註等欄；程式寫的固定費用分錄只有 A、E、F、I、L。"""
    return any(str(_cell(row, col)).strip() for col in (2, 3, 4, 7, 8, 10, 11))


def _manual_batch_rows(existing: list[list[object]], planned: list[list[object]]) -> list[int]:
    """財報裡已經有這批的分錄（同期別、同科目說明、同地區），而且那列帶銀行資料＝這批是手動記的，程式不要再寫（回傳列號）。"""
    wanted = {_fingerprint(row, tolerant=True)[1] for row in planned}
    return [n for n, row in enumerate(existing, start=1)
            if _has_bank_data(row) and _fingerprint(row, tolerant=True)[1] in wanted]


def _plan_year(plan: dict[str, object]) -> int | None:
    """分錄寫進期別所屬年度的財報（2026 年 12 月的固定費用在 1 月才轉帳，仍寫 2026 年財報）。"""
    period = str(plan.get("period") or "").strip()
    return int(period[:4]) if period[:4].isdigit() else None


def assert_plan_not_posted(plan: dict[str, object]) -> None:
    """銀行匯款前確認同批固定費用分錄尚未寫入，避免重複匯款。"""
    target = str(plan["area"])
    report_area = str(plan["report_area"])
    locations = [("台北", plan["taipei_rows"])]
    if report_area and plan["area_rows"]:
        locations.append((report_area, plan["area_rows"]))
    year = _plan_year(plan)
    for area, planned_rows in locations:
        spreadsheet_id, title = resolve_statement_location(area, "富邦更新", year=year)
        existing = _read_values(spreadsheet_id, title, "A:L")
        if _fingerprints(existing) & _fingerprints(planned_rows):
            label = f"{target}（{report_area}財報）" if report_area and report_area != target else target
            raise ValueError(f"{label} 已有相同固定費用分錄，未進行銀行匯款")


def _program_note() -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    return f"程式寫入：{TOOL_NAME}（tool-system）{datetime.now(ZoneInfo('Asia/Taipei')):%Y-%m-%d %H:%M}"


def _append_statement_rows(spreadsheet_id: str, title: str, existing: list[list[object]], rows: list[list[object]]) -> int:
    if not rows:
        return 0
    # A 欄整欄可能預先放核取方塊；B 是一般交易資料，固定費用分錄則會寫 E/F/I。
    # 因此尾端不能只看 B，否則下一批會覆蓋上一批固定費用。
    last_data = max(
        (
            idx
            for idx, row in enumerate(existing, start=1)
            if any(str(_cell(row, col)).strip() for col in (2, 5, 6, 9))
        ),
        default=1,
    )
    start_row, end_row = last_data + 1, last_data + len(rows)
    service = get_sheets_service()
    properties = _sheet_properties(service, spreadsheet_id, title)
    sheet_id = int(properties["sheetId"])
    row_count = int((properties.get("gridProperties") or {}).get("rowCount", 0))
    source = {"sheetId": sheet_id, "startRowIndex": last_data - 1, "endRowIndex": last_data, "startColumnIndex": 0, "endColumnIndex": 12}
    destination = {"sheetId": sheet_id, "startRowIndex": start_row - 1, "endRowIndex": end_row, "startColumnIndex": 0, "endColumnIndex": 12}
    requests = []
    if end_row > row_count:
        requests.append({"appendDimension": {
            "sheetId": sheet_id,
            "dimension": "ROWS",
            "length": end_row - row_count,
        }})
    requests.extend([
        {"copyPaste": {"source": source, "destination": destination, "pasteType": "PASTE_FORMAT", "pasteOrientation": "NORMAL"}},
        {"copyPaste": {"source": source, "destination": destination, "pasteType": "PASTE_DATA_VALIDATION", "pasteOrientation": "NORMAL"}},
        # 2026-12-02 Jenny：程式用 Jenny 帳號寫入，版本記錄分不出是誰改的 → L 欄加註解標明是程式寫的
        {"updateCells": {"range": {"sheetId": sheet_id, "startRowIndex": start_row - 1, "endRowIndex": end_row,
                                   "startColumnIndex": 11, "endColumnIndex": 12},
                         "rows": [{"values": [{"note": _program_note()}]} for _ in rows], "fields": "note"}},
    ])
    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": requests},
    ).execute()
    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"'{title}'!A{start_row}:L{end_row}",
        valueInputOption="USER_ENTERED",
        body={"values": rows},
    ).execute()
    try:  # 執行Log 記下寫到哪幾列，之後查版本記錄才知道哪些是程式寫的
        log_execution(TOOL_NAME, "", "寫入", f"{title} 第 {start_row}～{end_row} 列（{len(rows)} 列，試算表 {spreadsheet_id}）")
    except Exception:
        pass
    return len(rows)


def preview_fixed_expenses(period: str, area: str = "全區", lenient: bool = False) -> dict[str, object]:
    """唯讀預覽符合條件的地區、來源科目、金額與第 72 列匯款總額。
    lenient＝盤點用：41～71 列有值的都列入（見 _build_plan）。"""
    period = (period or "").strip()
    if not re.fullmatch(r"20\d{2}(0[1-9]|1[0-2])", period):
        raise ValueError("請輸入 6 位數期別（YYYYMM），例如 202608")
    area = "桃園" if area == "家電" else area
    targets = list(AREAS) if area == "全區" else [area]
    if any(target not in AREAS for target in targets):
        raise ValueError("請選擇台中／桃園／新竹／高雄／學院／全區")

    values = _marketing_values(period, targets)
    plans = [
        plan
        for target in targets
        if (plan := _build_target_plan(values, period, target, lenient=lenient))
    ]
    processed = {str(plan["area"]) for plan in plans}
    return {
        "period": period,
        "plans": plans,
        "skipped_areas": [target for target in targets if target not in processed],
    }


def missing_entry_count(plan: dict[str, object]) -> int:
    """台北／分店財報還缺幾列本批固定費用分錄（0＝都寫好了）。"""
    report_area = str(plan["report_area"])
    locations = [("台北", plan["taipei_rows"])]
    if report_area and plan["area_rows"]:
        locations.append((report_area, plan["area_rows"]))
    year = _plan_year(plan)
    missing = 0
    for area, planned_rows in locations:
        spreadsheet_id, title = resolve_statement_location(area, "富邦更新", year=year)
        existing = _read_values(spreadsheet_id, title, "A:L")
        missing += len(_missing_statement_rows(existing, planned_rows, area))
    return missing


def remit_status(period: str) -> list[dict[str, object]]:
    """每月 10 日盤點：各區（台中／桃園／新竹 行銷費用總表；高雄／學院 固定金額）是否已匯款給台北、分錄是否寫好。
    已匯款＝行銷總表第 74 列有日期，或台北富邦更新已有同批分錄。
    2026-12-01 Jenny：已匯款但財報分錄沒寫完的不能算完成，要能只補寫分錄（entries_only，不再匯款）。"""
    preview = preview_fixed_expenses(period, "全區")
    result = []
    for plan in preview.get("plans") or []:
        mark = str(plan.get("transfer_mark") or "").strip()
        try:
            missing = missing_entry_count(plan)
        except Exception as exc:
            missing, err = -1, str(exc)[:60]
        planned = len(plan["taipei_rows"]) + (len(plan["area_rows"]) if plan.get("report_area") else 0)
        posted_any = 0 <= missing < planned
        if missing < 0:
            done, entries_only, detail = bool(mark), False, (mark or "待匯款") + f"（財報讀取失敗：{err}）"
        elif missing == 0:
            done, entries_only, detail = True, False, mark or "財報已有分錄"
        elif mark:
            done, entries_only, detail = False, True, f"已匯 {mark}，待寫分錄 {missing} 列"
        elif posted_any:  # 財報已有部分分錄＝已匯過，只補分錄不再匯款
            done, entries_only, detail = False, True, f"財報部分分錄，待補 {missing} 列"
        else:
            done, entries_only, detail = False, False, "待匯款"
        result.append({"area": plan["area"], "total": int(plan["total"]), "memo": plan.get("memo", ""),
                       "fixed": bool(plan.get("fixed_amount")), "self_remit": bool(plan.get("self_remit")),
                       "entries_only": entries_only, "done": done, "detail": detail, "plan": plan})
    for area in preview.get("skipped_areas") or []:
        fixed = area in FIXED_AMOUNT_AREAS
        result.append({"area": area, "total": 0, "memo": "", "fixed": fixed, "self_remit": area in SELF_REMIT_AREAS,
                       "entries_only": False, "done": True,
                       "detail": FIXED_AMOUNT_SKIP_DETAIL if fixed else "第72列沒有金額", "plan": None})
    return result


def transfer_fixed_expenses(
    period: str,
    area: str = "全區",
    on_progress: Callable | None = None,
    *,
    allow_unmarked: bool = False,
    payment_date: str = "",
    selected_rows: dict[str, list[int]] | list[int] | set[int] | None = None,
) -> dict[str, object]:
    period = (period or "").strip()
    if not re.fullmatch(r"20\d{2}(0[1-9]|1[0-2])", period):
        raise ValueError("請輸入 6 位數期別（YYYYMM），例如 202608")
    area = "桃園" if area == "家電" else area
    targets = list(AREAS) if area == "全區" else [area]
    if any(target not in AREAS for target in targets):
        raise ValueError("請選擇台中／桃園／新竹／高雄／學院／全區")

    log_execution(TOOL_NAME, area, "開始", f"期別：{period}")
    try:
        values = _marketing_values(period, targets)
        plans = [
            plan
            for target in targets
            if (
                # 有勾選科目＝照勾選列重算金額（盤點時列出的都能選）；沒勾選＝整批嚴格檢查
                plan := _build_target_plan(values, period, target, lenient=selected_rows is not None)
            )
        ]
        if selected_rows is not None:
            plans = [
                select_plan_rows(
                    plan,
                    selected_rows.get(str(plan["area"]), [])
                    if isinstance(selected_rows, dict)
                    else selected_rows,
                )
                for plan in plans
            ]
        written_rows = 0
        summaries = []
        for plan in plans:
            target = str(plan["area"])
            report_area = str(plan["report_area"])
            year = _plan_year(plan) or int(period[:4])
            tp_id, tp_title = resolve_statement_location("台北", "富邦更新", year=year)
            tp_existing = _read_values(tp_id, tp_title, "A:L")
            tp_rows = _missing_statement_rows(tp_existing, plan["taipei_rows"], f"台北／{tp_title}")
            written_rows += _append_statement_rows(tp_id, tp_title, tp_existing, tp_rows)
            tp_after = _read_values(tp_id, tp_title, "A:L")
            _reorder_statement_rows(tp_id, tp_title, tp_after, plan["taipei_rows"])
            ar_rows: list = []
            if report_area and plan["area_rows"]:  # 學院沒有財報，只記台北
                ar_id, ar_title = resolve_statement_location(report_area, "富邦更新", year=year)
                ar_existing = _read_values(ar_id, ar_title, "A:L")
                ar_rows = _missing_statement_rows(ar_existing, plan["area_rows"], f"{report_area}／{ar_title}")
                written_rows += _append_statement_rows(ar_id, ar_title, ar_existing, ar_rows)
                ar_after = _read_values(ar_id, ar_title, "A:L")
                _reorder_statement_rows(ar_id, ar_title, ar_after, plan["area_rows"])

            destination = f"（{report_area}財報）" if report_area and report_area != target else ""
            verb = "入帳" if plan.get("self_remit") else "匯款"
            summary = f"{target}{destination}：{verb} {int(plan['total']):,}，富邦分錄新增 {len(tp_rows) + len(ar_rows)} 列"
            summaries.append(summary)
            if on_progress:
                on_progress(summary, "success")
        skipped = [target for target in targets if target not in {str(plan["area"]) for plan in plans}]
        result = {"period": period, "processed_areas": len(plans), "statement_rows": written_rows, "request_rows": 0, "skipped_areas": skipped, "summaries": summaries}
        log_execution(TOOL_NAME, area, "完成", f"富邦分錄新增 {written_rows} 列；略過：{'、'.join(skipped) or '無'}")
        return result
    except Exception as exc:
        log_execution(TOOL_NAME, area, "失敗", str(exc))
        raise
