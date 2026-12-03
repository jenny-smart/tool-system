"""【整合執行】月初（1日所有排程）：依「功能」盤點各地區的執行狀態，盤點完勾選沒完成的直接執行。

每一列是一個功能、每一欄是一個地區（台北／台中／桃園／新竹／高雄），格子：
  ✅ 完成　❌ 沒完成／失敗　⏳ 已排入本機 Agent、執行中　— 這區不用做
全部地區都完成，「完成」欄打 ✅ 完成。

功能與狀態來源（期別＝上個月，例如 11/1 做 202610）：
  已退款／預收／儲值金結算／儲值金預收 → 主控表「月排程執行Log」各地區最新結果（排程或手動都算）
  儲值金彙整（完整流程）             → 「儲值金月度作業紀錄」期別欄各地區的結算／預收搬運時間
  藍新收／退款                       → Drive 有沒有 {期別}-2藍新收款／退款-{地區}.csv
  藍新發票                           → 「藍新發票總表」期別各地區的發票金額（查無發票先算 ❌，確認後才 ✅）
  發票紙本／發票中獎（單月期別才有）／發票PDF（台中） → 「鯨躍發票更新Log」
  現金缺口                           → 「現金缺口試算」日期是期別月底、各地區沒有「錯誤」
  固定費用（台北每月、台中單月）      → 請款記錄
  財報營收 ⑥–⑩／搬入營收總表＋財報  → 「財報營收盤點」完成紀錄
  富邦明細／元大明細                  → 各區財報最後一筆帳務日；台北／台中可排入 Mac 補下載，其他地區只顯示
執行（依序）：月排程（沒完成的地區逐區跑）→ 儲值金彙整 → 固定費用 → 紙本／中獎更新（讀 Drive，不用登入）
  → 排入本機 Agent：富邦／元大、台中紙本PDF、藍新（收退款＋發票，每區登入一次）、鯨躍、現金缺口
  （有排藍新時現金缺口跟在藍新後面算；沒排藍新就直接在這裡算）。
排程：每月 1 日 02:00～23:00 每小時用同一份盤點檢查，沒完成就在 Jenny 行事曆建提醒（只留最新一則，
  全部完成就刪掉）；固定費用、儲值金彙整沒做會自動補做（儲值金最多自動試 2 次）。
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Optional
from zoneinfo import ZoneInfo

TW_TZ = ZoneInfo("Asia/Taipei")
REMIND_CALENDAR_ID = "jenny@hers.com.tw"
LOG_ROOT = Path(__file__).resolve().parents[2] / "logs"
AREAS = ["台北", "台中", "桃園", "新竹", "高雄"]
PAGE = "Tools App【整合執行】月初（1日所有排程）→ 盤點 → 勾選 → 執行"

OK, FAIL, WAIT, NONE, NA = "✅", "❌", "⏳", "⚪", "—"
DONE_ICONS = {OK, NONE, NA}

MONTHLY_LOG_SHEET = "月排程執行Log"
VIP_LOG_SHEET = "儲值金月度作業紀錄"
NEWEBPAY_INVOICE_SHEET = "藍新發票總表"
EI_LOG_SHEET = "鯨躍發票更新Log"
CASH_GAP_SHEET = "現金缺口試算"
# 月排程：(列 key, 顯示名稱＝月排程 Log 的「功能」, scheduler target)；依這個順序執行
# 2026-12-02 Jenny：儲值金結算 → 儲值金預收 →（儲值金彙整）→ 已退款 → 預收
MONTHLY_JOBS = [("stored_value_settlement", "儲值金結算", "stored_value_settlement"),
                ("stored_value_prepaid", "儲值金預收", "stored_value_prepaid"),
                ("refund_report", "已退款", "refund_report"), ("prepaid_report", "預收", "prepaid_report")]
VIP_SOURCE_JOBS = ("stored_value_settlement", "stored_value_prepaid")  # 儲值金彙整要先有這兩個
VIP_KEY, VIP_LABEL = "vip_full_pipeline", "儲值金彙整（完整流程）"
VIP_NO_SOURCE = 2  # runner.run_vip_full_pipeline：期別資料夾沒有結算／預收來源檔
# 月排程總根目錄（03 服務分潤表），跟 scheduled_monthly.yml 的 MONTHLY_ROOT_FOLDER_ID 相同
MONTHLY_ROOT_FOLDER_DEFAULT = "1t0B8BdUKBvaS6TM40-hpodUnxeZr3eWe"
PDF_AREAS = ("台中",)
STATEMENT_REPORTS = [("fubon", "富邦明細", "富邦更新", "fubon.download"),
                     ("yuanta", "元大明細", "元大更新", "yuanta.download")]
AGENT_STATEMENT_AREAS = ("台北", "台中")
# 要人工驗證碼、月初整合執行（month_start_queue）才排入的列：排入的鐘點前排程不提醒
AGENT_ROW_KEYS = {"cetustek_download", "newebpay_files", "newebpay_invoice", "newebpay_balance", "paper", "prize", "pdf"}

# 盤點表的順序與顯示名稱（2026-12-02 Jenny）；月排程 Log 仍用 MONTHLY_JOBS 的名稱比對
ROW_ORDER = (
    "stored_value_settlement", "stored_value_prepaid", "vip_full_pipeline", "refund_report", "prepaid_report",
    "cetustek_download", "prize", "paper", "pdf",
    "newebpay_files", "newebpay_invoice", "newebpay_balance",
    "revenue_cash_flow", "revenue_export", "fubon", "yuanta", "cash_gap", "fixed",
    # 每月 5 日／10 日（collect_mid_rows）
    "fixed_mail", "fixed_remit",
)
MID_ROW_KEYS = ("fixed_mail", "fixed_remit")
DISPLAY_LABELS = {
    "refund_report": "已退款（每月限執行一次，除非手動執行）",
    "prepaid_report": "預收（每月限執行一次，除非手動執行）",
    "cetustek_download": "鯨躍發票（每月各區鯨躍發票下載）",
    "pdf": "統編發票PDF（目前僅台中）",
    "newebpay_files": "藍新收／退款",
    "fixed_remit": "各區固定費用",
}
REMIT_AREAS = ("台中", "桃園", "新竹")  # 讀行銷費用總表的地區（高雄／學院另一列）


def order_rows(rows: list[dict]) -> list[dict]:
    """依 ROW_ORDER 排列並換成顯示名稱；不在清單的列放最後。"""
    rank = {key: index for index, key in enumerate(ROW_ORDER)}
    for row in rows:
        row["label"] = DISPLAY_LABELS.get(row["key"], row["label"])
    return sorted(rows, key=lambda r: rank.get(r["key"], len(ROW_ORDER)))


def cetustek_download_cells(names, period: str, not_before: Optional[date] = None) -> dict[str, tuple[str, str]]:
    """鯨躍每月下載：Drive 有「{期別}-2發票-{地區}.zip」（高雄由新竹複製一份）且是 not_before 以後下載的。"""
    times = names if isinstance(names, dict) else {}
    cells = {}
    for area in AREAS:
        name = f"{period}-2發票-{area}.zip"
        if name not in names:
            cells[area] = (FAIL, "Drive 沒有鯨躍發票檔")
        elif too_early(times.get(name), not_before):
            cells[area] = (FAIL, f"{run_date(times[name]):%m/%d} 下載；{_early_text(not_before)}")
        else:
            cells[area] = (OK, "已下載歸檔")
    return cells


def prize_download_cells(names, prize: str, not_before: Optional[date] = None) -> dict[str, tuple[str, str]]:
    """雙月中獎發票：Drive 有「{中獎期別}中獎發票-{地區}.zip」且是 not_before 以後下載的。"""
    times = names if isinstance(names, dict) else {}
    cells = {}
    for area in AREAS:
        name = f"{prize}中獎發票-{area}.zip"
        if name not in names:
            cells[area] = (FAIL, "Drive 沒有中獎清冊")
        elif too_early(times.get(name), not_before):
            cells[area] = (FAIL, f"{run_date(times[name]):%m/%d} 下載；{_early_text(not_before)}")
        else:
            cells[area] = (OK, "已下載歸檔")
    return cells


def merge_update_cells(paper: dict, prize: dict) -> dict[str, tuple[str, str]]:
    """紙本發票更新＋中獎發票更新：兩個都成功才算完成（沒有中獎期別時只看紙本）。"""
    cells = {}
    for area in AREAS:
        parts = [("紙本", paper.get(area, (NA, "")))] + ([("中獎", prize.get(area, (NA, "")))] if prize else [])
        needed = [(name, cell) for name, cell in parts if cell[0] != NA]
        if not needed:
            cells[area] = (NA, "")
        elif all(cell[0] == OK for _n, cell in needed):
            cells[area] = (OK, "＋".join(f"{name} {cell[1]}" for name, cell in needed))
        else:
            cells[area] = (FAIL, "；".join(f"{name}：{cell[1]}" for name, cell in needed if cell[0] != OK))
    return cells


FIXED_AMOUNT_COLUMNS = {"高雄": "高雄", "學院": "台北"}  # 學院不在表格欄位，分錄寫台北財報 → 顯示在台北欄


def fixed_remit_row(period: str, status, err: str = "") -> dict:
    """各區固定費用（2026-12-02 Jenny，高雄及學院併在這裡）：
    - 台中／桃園／新竹：讀行銷費用總表期別那欄，10 日匯款並加入台北財報分錄
    - 高雄／學院：期別單月加入台北財報分錄（當月＋次月）；期別雙月不記。學院顯示在台北欄"""
    label = "各區固定費用"
    nxt = f"{int(period[:4]) + (period[4:] == '12')}{1 if period[4:] == '12' else int(period[4:]) + 1:02d}"
    odd = int(period[4:6]) % 2 == 1
    note = (f"台中／桃園／新竹讀行銷費用總表 {period[:4]}.{period[4:]} 那欄，10 日匯款；"
            + (f"高雄及學院記 {period[:4]}/{period[4:]}、{nxt[:4]}/{nxt[4:]}（台北欄＝學院）" if odd else "高雄及學院單月執行不用記"))
    required = REMIT_AREAS + (tuple(FIXED_AMOUNT_COLUMNS.values()) if odd else ())
    if status is None:
        return make_row("fixed_remit", label, _error_cells(err), "", required=required, remind=False, note=note)
    by_area = {s["area"]: s for s in status}
    cells = {a: (NA, "") for a in AREAS}
    for area in REMIT_AREAS:
        item = by_area.get(area)
        if item is None or item["detail"] == "第72列沒有金額":
            cells[area] = (NA, (item or {}).get("detail", ""))
        else:
            cells[area] = (OK if item["done"] else FAIL, item["detail"])
    for area, col in FIXED_AMOUNT_COLUMNS.items():
        item = by_area.get(area)
        if not odd:
            cells[col] = (NA, f"{area}：單月執行不用記")
        elif item is None:
            cells[col] = (FAIL, f"{area}：沒有計畫")
        else:
            cells[col] = (OK if item["done"] else FAIL, f"{area}：{item['detail']}")
    return make_row("fixed_remit", label, cells, "fixed_remit", required=required, note=note, remind=False,
                    extra={"remit": {s["area"]: {"entries_only": s.get("entries_only")} for s in status}})


def run_fixed_amount_entries(row: dict, period: str, messages: list[str], runner=None) -> None:
    """各區固定費用列裡的高雄／學院：直接加入台北財報分錄（不經銀行）。"""
    from tools.finance_management.fixed_expense_transfer import transfer_fixed_expenses

    runner = runner or transfer_fixed_expenses
    column_to_area = {col: area for area, col in FIXED_AMOUNT_COLUMNS.items()}
    for col in row.get("todo", []):
        area = column_to_area.get(col)
        if not area:
            continue
        try:
            res = runner(period, area)
            messages.append(f"✅ {row['label']}／{area}：台北財報分錄新增 {res['statement_rows']} 列")
        except Exception as exc:
            messages.append(f"❌ {row['label']}／{area}：{str(exc)[:200]}")


def fixed_mail_row(period: str, status, err: str = "") -> dict:
    """台北固定費用（眾點／震旦行／Amazon）：加入請款記錄／台北期別月份（例 202611 記 2026.11）；台灣連線在月度盤點。
    信件可能 1 日還沒到，5／8／10 日排程會再查信，所以月初不提醒。"""
    label = "台北固定費用（眾點／震旦行／Amazon）"
    if status is None:
        return make_row("fixed_mail", label, _error_cells(err), "", required=("台北",), remind=False)
    names = {"Amazon Web Services": "Amazon"}
    missing = [names.get(k, k) for k, done in status.items() if not done]
    cells = {a: (NA, "") for a in AREAS}
    cells["台北"] = (FAIL, "未新增：" + "、".join(missing)) if missing else (OK, f"{period[:4]}.{period[4:]} 已新增")
    return make_row("fixed_mail", label, cells, "fixed_mail", required=("台北",), remind=False,
                    note="5／8／10 日排程也會查信", extra={"mail_items": [k for k, done in status.items() if not done],
                                                       "mail_status": dict(status)})


# 排入的鐘點以主控表「排程設定」month_start_queue 的時間為準；讀不到時用這個（2026-11-11 排程設定是 09:00）
MONTH_START_QUEUE_HOUR = 9


def queue_hour(log: Callable[[str], None] = lambda _t: None) -> int:
    """month_start_queue 在「排程設定」的第一個時間（鐘點）。"""
    try:
        from tools.scheduling.schedule_settings import get_rule

        rule = get_rule("month_start_queue", log=log)
        if rule and rule.times:
            return int(rule.times[0][:2])
    except Exception as exc:
        log(f"⚠️ 讀不到 month_start_queue 的排程時間，用 {MONTH_START_QUEUE_HOUR}:00：{exc}")
    return MONTH_START_QUEUE_HOUR


# ── 讀資料 ────────────────────────────────────────────

def _read_master(sheet: str, rng: str) -> list[list]:
    from tools.common.config_loader import get_master_spreadsheet_id, get_sheets_service

    return get_sheets_service().spreadsheets().values().get(
        spreadsheetId=get_master_spreadsheet_id(), range=f"'{sheet}'!{rng}").execute().get("values", [])


def _drive_names(name_contains: str) -> dict[str, str]:
    """{檔名: 修改時間}（同名取最新），用來判斷是不是 1 日以後下載的。"""
    from services.google_auth import get_drive_service

    files = get_drive_service().files().list(
        q=f"name contains '{name_contains}' and trashed=false", fields="files(name,modifiedTime)", pageSize=200,
        supportsAllDrives=True, includeItemsFromAllDrives=True).execute().get("files", [])
    result: dict[str, str] = {}
    for f in files:
        if f["name"] not in result or f.get("modifiedTime", "") > result[f["name"]]:
            result[f["name"]] = f.get("modifiedTime", "")
    return result


def previous_period(day: date) -> str:
    return (day.replace(day=1) - timedelta(days=1)).strftime("%Y%m")


def period_end(period: str) -> date:
    from calendar import monthrange

    year, month = int(period[:4]), int(period[4:])
    return date(year, month, monthrange(year, month)[1])


# ── 各功能逐區狀態（純邏輯，方便測試） ─────────────────────

def _cell(row: list, index: int) -> str:
    return str(row[index]).strip() if row and index < len(row) else ""


def run_date(text) -> Optional[date]:
    """執行紀錄的時間（2026-12-01 05:03:11、2026/12/1 05:03、ISO UTC）→ 台北日期；讀不出來回傳 None。"""
    raw = str(text or "").strip()
    if "T" in raw and raw.endswith("Z"):  # Drive 的 modifiedTime 是 UTC
        try:
            return (datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(TW_TZ)).date()
        except ValueError:
            return None
    match = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", raw)
    return date(int(match.group(1)), int(match.group(2)), int(match.group(3))) if match else None


def too_early(text, not_before: Optional[date]) -> bool:
    """2026-11 Jenny：期別 202611 要 12/1（含）以後執行才算完成（之前試跑的資料不完整）。"""
    if not_before is None:
        return False
    when = run_date(text)
    return when is not None and when < not_before


# 2026-12-01 Jenny：⑨ 搬運ATM 要等月底 ATM 資料進來——1 日 08:00 富邦明細下載（Mac）＋ATM 工作表同步，
# 所以 ⑥–⑩ 金流對帳在 1 日 09:00 前跑的不算完成（排程 revenue_reconcile 也從 09:00 開始），而且該區富邦明細要已到月底。
ATM_READY = (9, 0)


def run_datetime(text) -> Optional[datetime]:
    """「2026/12/01 07:31:22」「2026-12-01 07:31」→ 台北時間；沒有時間的回傳 None。"""
    match = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})[ T](\d{1,2}):(\d{2})", str(text or "").strip())
    if not match:
        return None
    y, mo, d, h, mi = (int(x) for x in match.groups())
    return datetime(y, mo, d, h, mi, tzinfo=TW_TZ)


def atm_too_early(text, day: date) -> bool:
    when = run_datetime(text)
    return when is not None and when < datetime(day.year, day.month, day.day, *ATM_READY, tzinfo=TW_TZ)


def _early_text(not_before: date) -> str:
    return f"{not_before:%m/%d} 前執行的不算（資料不完整），要重跑"


def monthly_cells(values: list[list], label: str, period2: str,
                  not_before: Optional[date] = None) -> dict[str, tuple[str, str]]:
    """月排程執行Log（A 時間、C 功能、E 區域、F 期別、I 結果）：各地區最新一筆；只有 all 成功那筆也算。
    not_before：這天以前執行的不算完成。"""
    latest: dict[str, list] = {}
    for row in values[1:]:
        if _cell(row, 2) == label and _cell(row, 5) == period2:
            latest[_cell(row, 4)] = row
    cells = {}
    for area in AREAS:
        row = latest.get(area)
        if row is None and _cell(latest.get("all", []), 8) == "成功":
            row = latest["all"]
        if row is None:
            cells[area] = (FAIL, "沒有執行紀錄")
        elif _cell(row, 8) == "成功" and too_early(_cell(row, 0), not_before):
            cells[area] = (FAIL, f"{_cell(row, 0)} 執行；{_early_text(not_before)}")
        elif _cell(row, 8) == "成功":
            cells[area] = (OK, _cell(row, 0))
        elif _cell(row, 8) == "執行中":
            cells[area] = (WAIT, "執行中")
        else:
            cells[area] = (FAIL, f"{_cell(row, 8)}：{_cell(row, 9)[:60]}")
    return cells


def vip_cells(values: list[list], period: str, not_before: Optional[date] = None) -> dict[str, tuple[str, str]]:
    """儲值金月度作業紀錄：期別欄「{地區}儲值金結算搬運時間」「{地區}儲值金預收搬運時間」都有值，
    而且「計算完成時間」有值（公式全部套完；2026-12-01 套公式撞到寫入上限、搬運完成卻沒算完）＝完成。"""
    header = [str(v).strip() for v in (values[0] if values else [])]
    if period not in header:
        return {area: (FAIL, "還沒有這個期別的紀錄") for area in AREAS}
    col = header.index(period)
    rows = {_cell(r, 0): _cell(r, col) for r in values[1:] if r}
    cells = {}
    for area in AREAS:
        moved = [rows.get(f"{area}儲值金{kind}搬運時間", "") for kind in ("結算", "預收")]
        calc = rows.get("計算完成時間", "")
        if all(moved) and not calc:
            cells[area] = (FAIL, "公式沒套完（沒有計算完成時間），要重跑")
        elif all(moved) and too_early(calc, not_before):
            cells[area] = (FAIL, f"{calc} 計算；{_early_text(not_before)}")
        elif all(moved) and any(too_early(m, not_before) for m in moved):
            cells[area] = (FAIL, f"{min(moved)} 搬運；{_early_text(not_before)}")
        else:
            cells[area] = (OK, max(moved)) if all(moved) else (FAIL, f"搬運 {sum(1 for m in moved if m)}／2")
    return cells


def newebpay_file_cells(names, period: str, not_before: Optional[date] = None) -> dict[str, tuple[str, str]]:
    """names：檔名清單，或 {檔名: 修改時間}（有時間才檢查是不是 not_before 以後下載的）。"""
    times = names if isinstance(names, dict) else {}
    cells = {}
    for area in AREAS:
        files = [f"{period}-2藍新{kind}-{area}.csv" for kind in ("收款", "退款")]
        has = [f in names for f in files]
        if not all(has):
            cells[area] = (FAIL, "缺" + "、".join(k for k, h in zip(("收款", "退款"), has) if not h))
        elif any(too_early(times.get(f), not_before) for f in files):
            cells[area] = (FAIL, f"{min(run_date(times[f]) for f in files):%m/%d} 下載；{_early_text(not_before)}")
        else:
            cells[area] = (OK, "收款＋退款")
    return cells


def newebpay_invoice_cells(values: list[list], period: str) -> dict[str, tuple[str, str]]:
    """藍新發票總表（A 地區、B 月份、D 金額、F 狀態）：有金額 ✅；只有「查無發票」先算 ❌，
    要 Jenny 在盤點頁按「確認沒有發票」（寫成金額 0、狀態「確認無發票」）才算 ✅（2026-11 Jenny）。"""
    rows: dict[str, list] = {}
    for row in values[1:]:
        if _cell(row, 1) == period:
            area = _cell(row, 0)
            if _cell(row, 3) or area not in rows:
                rows[area] = row
    from tools.newebpay.month_close import NO_INVOICE_AREAS

    cells = {}
    for area in AREAS:
        row = rows.get(area)
        if area in NO_INVOICE_AREAS:
            cells[area] = (NA, "不用算藍新發票金額")
        elif row is None:
            cells[area] = (FAIL, "還沒有資料")
        elif _cell(row, 5) == CONFIRMED_NO_INVOICE:
            cells[area] = (OK, CONFIRMED_NO_INVOICE)
        elif _cell(row, 3):
            cells[area] = (OK, f"NT$ {_cell(row, 3)}")
        else:
            cells[area] = (FAIL, f"{NO_INVOICE_PREFIX}（{_cell(row, 5) or '查無發票'}），請確認")
    return cells


NO_INVOICE_PREFIX = "查無發票"
CONFIRMED_NO_INVOICE = "確認無發票"


def unconfirmed_no_invoice_areas(row: dict) -> list[str]:
    """藍新發票那一列，「查無發票、還沒確認」的地區（盤點頁要顯示確認按鈕）。"""
    return [a for a in row["todo"] if row["cells"][a][1].startswith(NO_INVOICE_PREFIX)]


def confirm_no_invoice(area: str, period: str, values: Optional[list[list]] = None, write=None) -> int:
    """Jenny 確認某區某期別沒有藍新手續費發票：「藍新發票總表」那一列寫金額 0、狀態「確認無發票」。
    現金缺口的藍新發票金額本來就算 0，不受影響。回傳更新的列號。"""
    if values is None:
        values = _read_master(NEWEBPAY_INVOICE_SHEET, "A:F")
    target = None
    for index, row in enumerate(values[1:], start=2):
        if _cell(row, 0) == area and _cell(row, 1) == period and not _cell(row, 3):
            target = index
    if target is None:
        raise RuntimeError(f"藍新發票總表找不到 {area} {period} 的查無發票列")
    if write is None:
        from tools.common.config_loader import get_master_spreadsheet_id, get_sheets_service

        def write(rng, vals):
            get_sheets_service().spreadsheets().values().update(
                spreadsheetId=get_master_spreadsheet_id(), range=f"'{NEWEBPAY_INVOICE_SHEET}'!{rng}",
                valueInputOption="USER_ENTERED", body={"values": vals}).execute()
    write(f"D{target}", [[0]])
    write(f"F{target}", [[CONFIRMED_NO_INVOICE]])
    return target


def ei_log_cells(values: list[list], function: str, period: str, areas=tuple(AREAS),
                 not_before: Optional[date] = None) -> dict[str, tuple[str, str]]:
    """鯨躍發票更新Log（A 時間、B 功能、C 地區、D 期別、E 狀態、F 筆數、G 訊息）：各地區最新一筆。"""
    latest: dict[str, list] = {}
    for row in values[1:]:
        if _cell(row, 1) == function and _cell(row, 3) == period:
            latest[_cell(row, 2)] = row
    cells = {}
    for area in AREAS:
        if area not in areas:
            cells[area] = (NA, "")
            continue
        row = latest.get(area)
        if row is None:
            cells[area] = (FAIL, "沒有執行紀錄")
        elif _cell(row, 4) == "成功" and too_early(_cell(row, 0), not_before):
            cells[area] = (FAIL, f"{_cell(row, 0)} 執行；{_early_text(not_before)}")
        elif _cell(row, 4) == "成功":
            cells[area] = (OK, f"{_cell(row, 5) or 0} 筆")
        else:
            cells[area] = (FAIL, f"{_cell(row, 4)}：{_cell(row, 6)[:60]}")
    return cells


def cash_gap_cells(values: list[list], period: str) -> dict[str, tuple[str, str]]:
    """現金缺口試算（第 1 列地區、第 2 列日期）：日期是期別月底、該區沒有「錯誤」才算完成。"""
    header = [str(v).strip() for v in (values[0] if values else [])]
    dates = values[1] if len(values) > 1 else []
    want = period_end(period).strftime("%Y/%m/%d")
    cells = {}
    for area in AREAS:
        if area not in header:
            cells[area] = (FAIL, "還沒有資料")
            continue
        col = header.index(area)
        if _cell(dates, col).replace("-", "/") != want:
            cells[area] = (FAIL, f"還沒算到 {want}")
            continue
        errors = [_cell(r, 0) for r in values[2:] if _cell(r, col).startswith("錯誤")]
        cells[area] = (FAIL, "出錯：" + "、".join(errors)) if errors else (OK, want)
    return cells


def newebpay_balance_cells(values: list[list], period: str) -> dict[str, tuple[str, str]]:
    """現金缺口試算「藍新帳務日期／金額」兩列：日期是查詢時間，要在期別隔月 1 日（含）以後才算這個期別查過 ✅
    （2026-11-29 Jenny：只有 12/1 以後查的才算 11 月）。高雄跟新竹同一帳號 —。"""
    from tools.newebpay.account_balance import AMOUNT_LABEL, DATE_LABEL, NO_BALANCE_AREAS

    header = [str(v).strip() for v in (values[0] if values else [])]
    rows = {_cell(r, 0): r for r in values}
    start = period_end(period) + timedelta(days=1)
    cells = {}
    for area in AREAS:
        if area in NO_BALANCE_AREAS:
            cells[area] = (NA, "跟新竹同一個藍新帳號")
            continue
        col = header.index(area) if area in header else -1
        when = _cell(rows.get(DATE_LABEL, []), col) if col >= 0 else ""
        amount = _cell(rows.get(AMOUNT_LABEL, []), col) if col >= 0 else ""
        try:
            day = date.fromisoformat(when[:10].replace("/", "-"))
        except ValueError:
            day = None
        cells[area] = (OK, f"{when} NT$ {amount}") if day and day >= start else \
            (FAIL, f"還沒查（目前 {when or '空白'}）")
    return cells


def _agent_wait(cells: dict, waiting: bool) -> dict:
    """已排入本機 Agent、還在跑的：沒完成的格子改成 ⏳。"""
    if not waiting:
        return cells
    return {a: ((WAIT, "已排入本機 Agent") if icon == FAIL else (icon, text)) for a, (icon, text) in cells.items()}


def make_row(key: str, label: str, cells: dict, action: str, required=tuple(AREAS), note: str = "",
             remind: bool = True, extra: Optional[dict] = None) -> dict:
    todo = [a for a in AREAS if a in required and cells.get(a, (NA, ""))[0] not in DONE_ICONS]
    waiting = any(cells.get(a, (NA, ""))[0] == WAIT for a in todo)
    row = {"key": key, "label": label, "cells": cells, "action": action, "todo": todo,
           "done": not todo, "runnable": bool(todo) and not waiting and bool(action), "remind": remind,
           "note": note}
    row.update(extra or {})
    return row


def summary_text(row: dict) -> str:
    return "完成" if row["done"] else "未完成：" + "、".join(f"{a}{row['cells'][a][0]}" for a in row["todo"])


# ── 盤點 ──────────────────────────────────────────────

def _error_cells(text: str) -> dict:
    return {area: (FAIL, text) for area in AREAS}


def collect_rows(day: date, log: Callable[[str], None] = print, readers: Optional[dict] = None) -> list[dict]:
    """day＝那個月的 1 日（期別＝上個月）。readers 可替換讀資料的函式（測試用）。"""
    from tools.finance_management import month_start_batch as msb
    from tools.invoice_center.invoice_archive import previous_prize_period

    if not readers:  # 實際讀 Google：429（每分鐘讀取上限）自動等一下再重試，不要直接算 ❌
        try:
            from services.google_api_retry import install_googleapiclient_retry

            install_googleapiclient_retry()
        except Exception:
            pass
    readers = readers or {}
    period = previous_period(day)

    def read(name: str, default):
        try:
            return readers.get(name, default)(), ""
        except Exception as exc:
            return None, f"讀取{name}失敗：{str(exc)[:120]}"

    rows: list[dict] = []
    monthly, err = read("月排程執行Log", lambda: _read_master(MONTHLY_LOG_SHEET, "A:J"))
    # 已退款排在月底 21:00（月底當天要跑完），其他都要 1 日（含）以後執行才算
    for key, label, _target in MONTHLY_JOBS:
        not_before = period_end(period) if key == "refund_report" else day
        cells = monthly_cells(monthly, label, f"{period}-2", not_before) if monthly is not None else _error_cells(err)
        rows.append(make_row(key, label, cells, "monthly"))
    vip, err = read("儲值金月度作業紀錄", lambda: _read_master(VIP_LOG_SHEET, "A1:ZZ120"))
    rows.append(make_row(VIP_KEY, VIP_LABEL, vip_cells(vip, period, day) if vip is not None else _error_cells(err),
                         "vip"))

    from tools.finance_management import revenue_batch
    revenue, err = read("財報營收盤點", lambda: revenue_batch.scan(f"{period}-2", AREAS))
    for group, key, required in (("cash_flow", "revenue_cash_flow", tuple(revenue_batch.RECONCILE_AREAS)),
                                 ("revenue", "revenue_export", tuple(AREAS))):
        if revenue is None:
            cells = _error_cells(err)
            label = dict((g, label) for g, label, _steps in revenue_batch.GROUPS)[group]
        else:
            selected = {r["area"]: r for r in revenue if r["step"] == group}
            label = next(label for g, label, _steps in revenue_batch.GROUPS if g == group)
            cells = {}
            for a in AREAS:
                item = selected.get(a, {})
                if a not in required:
                    cells[a] = (NA, "此任務不執行")
                elif item.get("done") and too_early(item.get("atm_time") or item.get("note", ""), day):
                    cells[a] = (FAIL, f"{item['note'][:24]}；{_early_text(day)}")
                elif item.get("done") and group == "cash_flow" and atm_too_early(item.get("atm_time"), day):
                    cells[a] = (FAIL, f"⑨ ATM {item['atm_time']} 搬的，{ATM_READY[0]:02d}:00 前月底 ATM 可能還沒進來"
                                      "（08:00 富邦明細下載＋ATM 工作表同步），要重跑")
                elif item.get("done"):
                    cells[a] = (OK, item["note"])
                else:
                    cells[a] = (FAIL, item.get("note", "尚無完成紀錄"))
        rows.append(make_row(key, label, cells, "revenue_batch", required=required,
                             extra={"revenue_group": group}))

    def list_agent_tasks():
        from tools.local_agent_queue import list_tasks

        return list_tasks(limit=500)

    tasks, _err = read("本機Agent任務", list_agent_tasks)

    def waiting(step: str) -> bool:
        task = msb.latest_task(tasks or [], step, period)
        return bool(task and task.get("status") in msb.ACTIVE)

    names, err = read("藍新收退款檔", lambda: _drive_names(f"{period}-2藍新"))
    cells = newebpay_file_cells(names, period, day) if names is not None else _error_cells(err)
    rows.append(make_row("newebpay_files", "藍新收／退款", _agent_wait(cells, waiting("newebpay")), "agent"))
    invoice, err = read("藍新發票總表", lambda: _read_master(NEWEBPAY_INVOICE_SHEET, "A:F"))
    cells = newebpay_invoice_cells(invoice, period) if invoice is not None else _error_cells(err)
    rows.append(make_row("newebpay_invoice", "藍新發票", _agent_wait(cells, waiting("newebpay")), "agent"))

    cetustek_wait = waiting("cetustek_download")
    names, err = read("鯨躍發票檔", lambda: _drive_names(f"{period}-2發票-"))
    cells = cetustek_download_cells(names, period, day) if names is not None else _error_cells(err)
    rows.append(make_row("cetustek_download", "鯨躍發票", _agent_wait(cells, cetustek_wait), "cetustek_download"))

    ei_log, err = read("鯨躍發票更新Log", lambda: _read_master(EI_LOG_SHEET, "A:G"))
    prize = previous_prize_period(period)
    # 2026-12-02 Jenny：「雙月中獎發票」＝鯨躍中獎清冊下載（Drive {期別}中獎發票-{地區}.zip）；
    # 「發票紙本及中獎發票更新作業」＝紙本發票更新＋中獎發票更新（寫進年度發票檔）
    if prize:
        names, name_err = read("鯨躍中獎發票檔", lambda: _drive_names(f"{prize}中獎發票-"))
        cells = prize_download_cells(names, prize, day) if names is not None else _error_cells(name_err)
        rows.append(make_row("prize", f"雙月中獎發票（{prize[4:6]}-{prize[6:]}）", _agent_wait(cells, cetustek_wait),
                             "cetustek_download", extra={"prize_period": prize}))
    else:
        rows.append(make_row("prize", "雙月中獎發票", {a: (NA, "雙月沒有") for a in AREAS}, "",
                             note=f"{period} 是雙月，沒有單月中獎發票"))
    paper_cells = None
    if ei_log is None:
        cells = _error_cells(err)
    else:
        paper_cells = ei_log_cells(ei_log, "紙本發票更新", period, not_before=day)
        prize_cells = ei_log_cells(ei_log, "中獎發票更新", prize, not_before=day) if prize else {}
        cells = merge_update_cells(paper_cells, prize_cells)
    rows.append(make_row("paper", "發票紙本及中獎發票更新作業", _agent_wait(cells, cetustek_wait), "invoice_update",
                         extra={"prize_period": prize or "", "paper_cells": paper_cells or cells}))
    cells = ei_log_cells(ei_log, "紙本發票PDF建檔", period, PDF_AREAS, not_before=day) if ei_log is not None \
        else _error_cells(err)
    rows.append(make_row("pdf", "發票PDF（台中有統編）", _agent_wait(cells, cetustek_wait), "pdf", required=PDF_AREAS))

    cash, err = read("現金缺口試算", lambda: _read_master(CASH_GAP_SHEET, "A1:G40"))
    cells = cash_gap_cells(cash, period) if cash is not None else _error_cells(err)
    rows.append(make_row("cash_gap", "現金缺口", _agent_wait(cells, waiting("cash_gap")), "cash_gap"))
    from tools.newebpay.account_balance import NO_BALANCE_AREAS

    cells = newebpay_balance_cells(cash, period) if cash is not None else _error_cells(err)
    balance_row = make_row("newebpay_balance", "藍新帳務", _agent_wait(cells, waiting("newebpay")), "agent",
                           required=[a for a in AREAS if a not in NO_BALANCE_AREAS])
    after = next((i + 1 for i, r in enumerate(rows) if r["key"] == "newebpay_invoice"), len(rows))
    rows.insert(after, balance_row)

    rows.append(fixed_expense_row(day, log, readers))
    rows += statement_rows(day, readers, tasks=tasks or [])

    ignore_values, err = read("月初檢查不提醒", lambda: _read_master(IGNORE_SHEET, "A:D"))
    if err and "Unable to parse range" not in err and "HttpError 400" not in err:  # 還沒存過設定＝沒有這個分頁
        log(f"⚠️ {err}")
    return order_rows(apply_ignored(rows, read_ignored(ignore_values or [])))


def collect_mid_rows(day: date, log: Callable[[str], None] = print, readers: Optional[dict] = None) -> list[dict]:
    """每月 5 日／10 日（2026-12-02 Jenny：月初只留辦公室租金／管理費）。day＝那個月的 1 日，期別＝上個月：
    台北固定費用（眾點／震旦行／Amazon）、各區固定費用（含高雄及學院）。"""
    readers = readers or {}
    period = previous_period(day)

    def read(name: str, default):
        try:
            return readers.get(name, default)(), ""
        except Exception as exc:
            return None, f"讀取{name}失敗：{str(exc)[:120]}"

    def read_remit():
        from tools.finance_management.fixed_expense_transfer import remit_status

        return remit_status(period)

    def read_mail():
        from tools.finance_management.taipei_fixed_expense import mail_status

        return mail_status(period)

    mail, err = read("台北查信", read_mail)
    rows = [fixed_mail_row(period, mail, err)]
    remit, err = read("各區固定費用匯款", read_remit)
    rows.append(fixed_remit_row(period, remit, err))
    ignore_values, _err = read("月初檢查不提醒", lambda: _read_master(IGNORE_SHEET, "A:D"))
    return order_rows(apply_ignored(rows, read_ignored(ignore_values or [])))


# ── 不提醒：有些功能 Jenny 自己沒辦法完成（例如其他地區的富邦／元大明細），盤點照樣顯示 ❌，
#    但行事曆、1 日每小時檢查不再提醒（2026-11 Jenny）。設定存在主控表「月初檢查不提醒」，每個月都適用。
IGNORE_SHEET = "月初檢查不提醒"
IGNORE_HEADER = ["功能代碼", "功能", "地區", "設定時間"]


def read_ignored(values: list[list]) -> set[tuple[str, str]]:
    return {(_cell(r, 0), _cell(r, 2)) for r in values[1:] if _cell(r, 0) and _cell(r, 2)}


def apply_ignored(rows: list[dict], ignored: set[tuple[str, str]]) -> list[dict]:
    """每列加上 ignored（設定不提醒、還沒完成的地區）與 remind_todo（還要提醒的地區）。"""
    for row in rows:
        row["ignored"] = [a for a in row["todo"] if (row["key"], a) in ignored]
        row["remind_todo"] = [a for a in row["todo"] if a not in row["ignored"]]
    return rows


def ignore_options(rows: list[dict]) -> list[tuple[str, str, str]]:
    """可以設定不提醒的 (功能代碼, 功能, 地區)：這個功能要做的地區（— 的不列）。"""
    return [(r["key"], r["label"], a) for r in rows for a in AREAS if r["cells"].get(a, (NA, ""))[0] != NA]


def save_ignored(items: list[tuple[str, str, str]], write=None) -> int:
    """整份覆寫「月初檢查不提醒」：items＝[(功能代碼, 功能, 地區)]。分頁不存在會自動建。"""
    now = datetime.now(TW_TZ).strftime("%Y/%m/%d %H:%M")
    values = [IGNORE_HEADER] + [[k, label, area, now] for k, label, area in items]
    if write is None:
        from tools.common.config_loader import get_master_spreadsheet_id, get_sheets_service

        service, sid = get_sheets_service(), get_master_spreadsheet_id()
        titles = [s["properties"]["title"] for s in service.spreadsheets().get(
            spreadsheetId=sid, fields="sheets.properties.title").execute().get("sheets", [])]
        if IGNORE_SHEET not in titles:
            service.spreadsheets().batchUpdate(spreadsheetId=sid, body={"requests": [
                {"addSheet": {"properties": {"title": IGNORE_SHEET}}}]}).execute()
        service.spreadsheets().values().clear(spreadsheetId=sid, range=f"'{IGNORE_SHEET}'!A:D").execute()

        def write(vals):
            service.spreadsheets().values().update(
                spreadsheetId=sid, range=f"'{IGNORE_SHEET}'!A1", valueInputOption="RAW",
                body={"values": vals}).execute()
    write(values)
    return len(items)


def fixed_expense_row(day: date, log, readers: dict) -> dict:
    from tools.finance_management import fixed_expense_batch

    try:
        items = readers.get("固定費用", lambda: fixed_expense_batch.scan(day.strftime("%Y%m"), log=log))()
    except Exception as exc:
        cells = {a: (FAIL, f"讀取請款記錄失敗：{str(exc)[:80]}") if a in ("台北", "台中") else (NA, "") for a in AREAS}
        return make_row("fixed", "固定費用（辦公室租金）", cells, "", required=("台北", "台中"))
    cells = {}
    for area in AREAS:
        mine = [i for i in items if i["area"] == area and not i.get("info")]
        if not mine:
            info = [i for i in items if i["area"] == area and i.get("info")]
            cells[area] = (NA, info[0]["info"] if info else "")
            continue
        todo = [i for i in mine if i.get("default")]
        cells[area] = (FAIL, "未新增：" + "、".join(i["memo"] for i in todo)) if todo else (OK, f"{len(mine)} 筆已新增")
    return make_row("fixed", "固定費用（辦公室租金）", cells, "fixed", required=("台北", "台中"),
                    extra={"items": [i for i in items if i.get("default") and not i.get("info")]})


def last_workday_before(day: date) -> date:
    """day（某月 1 日）的前一個工作天＝上個月最後一個工作天。"""
    from tools.common.tw_holidays import is_workday

    current = day - timedelta(days=1)
    while not is_workday(current):
        current -= timedelta(days=1)
    return current


def last_statement_date(values: list[list]) -> Optional[date]:
    from tools.finance_management.cash_gap import COL_B, _cell as cg_cell, _parse_date

    dates = [d for row in values[1:] if (d := _parse_date(cg_cell(row, COL_B)))]
    return max(dates) if dates else None


def downloaded_through(tasks: list[dict], action: str, area: str) -> Optional[date]:
    """本機 Agent 已完成的明細下載任務（富邦／元大），這區下載到哪一天（params end_date 最大值）。"""
    best = None
    for task in tasks:
        if task.get("action") != action or task.get("status") != "completed":
            continue
        try:
            params = json.loads(task.get("params_json") or "{}")
            end = date.fromisoformat(str(params.get("end_date") or ""))
        except (ValueError, TypeError):
            continue
        if params.get("area") == area and (best is None or end > best):
            best = end
    return best


def statement_rows(day: date, readers: Optional[dict] = None, target: Optional[date] = None,
                   tasks: Optional[list[dict]] = None) -> list[dict]:
    """富邦／元大明細：已更新到月底才算完成。兩種情況都算：
      ① 財報最後一筆帳務日已到上個月最後一個工作天；
      ② 本機 Agent 已完成一次下載、而且下載到上個月月底以後（月底那幾天沒交易的帳戶，最後一筆本來就比較早，
         例如台中元大最後一筆 10/21，2026-11 Jenny 回報更新完仍是 ❌）。
    台北／台中可補做、會提醒；其他地區由各區處理，只看 ①。"""
    from tools.finance_management.cash_gap import _report_values

    read_values = (readers or {}).get("財報", _report_values)
    target = target or last_workday_before(day)
    month_end = day - timedelta(days=1)
    rows = []
    for key, label, report, action in STATEMENT_REPORTS:
        cells = {}
        for area in AREAS:
            try:
                last = last_statement_date(read_values(area, report))
                text = f"最後一筆 {last:%m/%d}" if last else "沒有資料"
                through = downloaded_through(tasks or [], action, area)
                if last and last >= target:
                    cells[area] = (OK, text)
                elif through and through >= month_end:
                    cells[area] = (OK, f"{text}（已下載到 {through:%m/%d}，之後沒有交易）")
                else:
                    cells[area] = (FAIL, f"{text}（要到 {target:%m/%d}，或下載到 {month_end:%m/%d} 以後）")
            except Exception as exc:
                from tools.finance_management.cash_gap import is_missing_account

                cells[area] = (NA, "沒有這個帳戶") if is_missing_account(exc, report) else \
                    (FAIL, f"讀取失敗：{str(exc)[:60]}")
        rows.append(make_row(key, label, cells, "statement", required=AGENT_STATEMENT_AREAS,
                             note="桃園／新竹／高雄由各區財務更新，只顯示、不提醒",
                             extra={"agent_action": action}))
    return rows


# ── 執行 ──────────────────────────────────────────────

def _run_monthly_here(target: str, period2: str, area: str, log: Callable[[str], None]) -> None:
    """在 Tools App 直接跑月排程（同月排程系統，失敗會丟例外）。"""
    import os

    from tools.scheduled_monthly.scheduler import main as run_monthly

    folder_id = os.getenv("MONTHLY_ROOT_FOLDER_ID", "").strip() or MONTHLY_ROOT_FOLDER_DEFAULT
    log(f"===== 月排程：{target}／{area}（{period2}） =====")
    run_monthly(target=target, folder_id=folder_id, area=area, period=period2)


NEWEBPAY_PART_LABELS = {"download": "藍新收退款", "invoice": "藍新發票", "balance": "藍新帳務"}
NEWEBPAY_ROW_PARTS = (("newebpay_files", "download"), ("newebpay_invoice", "invoice"), ("newebpay_balance", "balance"))


def newebpay_plan(by_key: dict) -> list[tuple[str, list[str]]]:
    """勾了「藍新收／退款」「藍新發票」哪幾列 → [(part, 地區)]。同一區兩邊都要做就一起做（只登入一次）。
    高雄跟新竹同一個帳號：高雄收退款改做新竹（會複製一份）。"""
    from tools.newebpay.month_close import COPY_AREAS

    alias = {copy: source for source, copies in COPY_AREAS.items() for copy in copies}
    need: dict[str, set] = {}
    for key, part in NEWEBPAY_ROW_PARTS:
        for area in by_key.get(key, {}).get("todo", []):
            need.setdefault(alias.get(area, area), set()).add(part)
    groups: dict[str, list[str]] = {}
    for area in sorted(need, key=AREAS.index):
        parts = [p for _k, p in NEWEBPAY_ROW_PARTS if p in need[area]]
        part = "all" if len(parts) == len(NEWEBPAY_ROW_PARTS) else ",".join(parts)
        groups.setdefault(part, []).append(area)
    return list(groups.items())


def _run_vip_here(day: date, log: Callable[[str], None]) -> int:
    from tools.scheduled_finance import runner

    runner.log = log  # 進度直接顯示在 Tools App 執行日誌
    return runner.run_vip_full_pipeline(day)


def _update_invoice_here(kind: str, area: str, period: str) -> int:
    from tools.invoice_center.invoice_archive import InvoiceArchiveProcessor

    processor = InvoiceArchiveProcessor()
    name = "紙本發票更新" if kind == "paper" else "中獎發票更新"
    try:
        count = processor.update_paper(area=area, yyyymm=period) if kind == "paper" else \
            processor.update_prize_period(area=area, period8=period)
    except Exception as exc:
        processor.write_update_log(function_name=name, area=area, period=period, status="失敗", message=str(exc))
        raise
    processor.write_update_log(function_name=name, area=area, period=period, status="成功", count=count)
    return count


def run_rows(rows: list[dict], day: date, create_task, log: Callable[[str], None] = print,
             created_by: str = "月初整合執行", runners: Optional[dict] = None,
             options: Optional[dict] = None) -> list[str]:
    """執行勾選的列（只做沒完成的地區）。runners 可替換執行函式（測試用）。回傳結果訊息。
    options["remit"]：各區固定費用要不要排入台中／桃園／新竹富邦匯款（預設不排，2026-12-02 Jenny）。"""
    options = options or {}
    from tools.finance_management import month_start_batch as msb

    runners = runners or {}
    run_monthly = runners.get("monthly", _run_monthly_here)
    run_vip = runners.get("vip", _run_vip_here)
    update_invoice = runners.get("invoice_update", _update_invoice_here)
    period = previous_period(day)
    by_key = {r["key"]: r for r in rows if r.get("runnable")}
    messages: list[str] = []
    steps: list[str] = []

    def run_monthly_jobs(keys) -> None:
        for key, label, target in MONTHLY_JOBS:
            if key not in keys:
                continue
            for area in by_key.get(key, {}).get("todo", []):
                try:
                    run_monthly(target, f"{period}-2", area, log)
                    messages.append(f"✅ {label}／{area}：完成")
                except Exception as exc:
                    messages.append(f"❌ {label}／{area}：{str(exc)[:200]}")

    # 儲值金結算 → 儲值金預收 → 儲值金彙整 → 已退款 → 預收（2026-12-02 Jenny）
    run_monthly_jobs(VIP_SOURCE_JOBS)
    if VIP_KEY in by_key:
        try:
            code = run_vip(day, log)
            if code == VIP_NO_SOURCE:
                # 期別資料夾沒有結算／預收檔（例如舊程式存到別的資料夾）：重跑兩個月排程再彙整一次
                messages.append(f"ℹ️ {VIP_LABEL}：找不到儲值金結算／預收檔，先重跑儲值金結算、儲值金預收")
                for target, label in (("stored_value_settlement", "儲值金結算"), ("stored_value_prepaid", "儲值金預收")):
                    try:
                        run_monthly(target, f"{period}-2", "all", log)
                        messages.append(f"✅ {label}（重跑）：完成")
                    except Exception as exc:
                        messages.append(f"❌ {label}（重跑）：{str(exc)[:200]}")
                code = run_vip(day, log)
            messages.append(f"✅ {VIP_LABEL}：完成" if code == 0 else f"❌ {VIP_LABEL}：失敗，請看執行日誌")
        except Exception as exc:
            messages.append(f"❌ {VIP_LABEL}：{exc}")
    run_monthly_jobs([key for key, _label, _target in MONTHLY_JOBS if key not in VIP_SOURCE_JOBS])
    if ("cetustek_download" in by_key or "prize" in by_key) and "cetustek_download" not in steps:
        steps.append("cetustek_download")  # 全區一起下載（每區登入一次），下載完自動更新紙本／中獎
    for key in ("revenue_cash_flow", "revenue_export"):
        row = by_key.get(key)
        if not row:
            continue
        try:
            from tools.finance_management import revenue_batch

            group = row["revenue_group"]
            failures = runners.get("revenue_batch", revenue_batch.run)(
                f"{period}-2", row["todo"], revenue_batch.expand_groups([group]), log=log)
            if failures:
                messages += [f"❌ {text}" for text in failures]
            else:
                messages.append(f"✅ {row['label']}／{'、'.join(row['todo'])}：完成")
        except Exception as exc:
            messages.append(f"❌ {row['label']}：{exc}")
    if "fixed" in by_key:
        from tools.finance_management.fixed_expense_batch import submit

        try:
            added = runners.get("fixed", submit)(by_key["fixed"]["items"], run_type="月初整合執行", log=log)
            messages.append("✅ 固定費用：" + "、".join(f"{a} 新增 {n} 筆" for a, n in added.items()))
        except Exception as exc:
            messages.append(f"❌ 固定費用：{exc}")
    row = by_key.get("paper")
    if row and "cetustek_download" in steps:
        messages.append(f"ℹ️ {row['label']}：鯨躍下載完會自動更新紙本／中獎，不另外執行")
    elif row:
        # 紙本發票更新＋中獎發票更新（有中獎期別才做中獎）
        kinds = [("paper", period, "紙本")] + ([("prize", row["prize_period"], "中獎")] if row.get("prize_period") else [])
        for area in row.get("todo", []):
            for kind, kind_period, name in kinds:
                try:
                    count = update_invoice(kind, area, kind_period)
                    messages.append(f"✅ {row['label']}／{area}／{name}：{count} 筆")
                except Exception as exc:
                    if "找不到檔案" in str(exc):  # Drive 還沒有鯨躍檔：排入鯨躍下載（下載完會自動更新）
                        if "cetustek_download" not in steps:
                            steps.append("cetustek_download")
                        messages.append(f"ℹ️ {row['label']}／{area}／{name}：Drive 還沒有鯨躍檔，改排入鯨躍下載")
                    else:
                        messages.append(f"❌ {row['label']}／{area}／{name}：{str(exc)[:200]}")
    remit_row = by_key.get("fixed_remit")
    remit_areas = [a for a in (remit_row or {}).get("todo", []) if a in REMIT_AREAS]
    # 已匯款只缺分錄：直接補寫台北／各區財報分錄（不經銀行、不用勾匯款）
    entries_only = [a for a in remit_areas if remit_row.get("remit", {}).get(a, {}).get("entries_only")]
    if entries_only:
        from tools.finance_management.fixed_expense_transfer import transfer_fixed_expenses

        write_entries = runners.get("fixed_entries", transfer_fixed_expenses)
        for area in entries_only:
            try:
                res = write_entries(period, area)
                messages.append(f"✅ 各區固定費用／{area}：已匯款，補寫財報分錄 {res['statement_rows']} 列")
            except Exception as exc:
                messages.append(f"❌ 各區固定費用／{area}：補寫分錄失敗：{str(exc)[:200]}")
    remit_areas = [a for a in remit_areas if a not in entries_only]
    if remit_areas and not options.get("remit"):
        messages.append(f"ℹ️ 各區固定費用／{'、'.join(remit_areas)}：沒有勾選「富邦匯款」，這次不匯款")
        remit_areas = []
    for area in remit_areas:
        task = create_task("fubon.fixed_expense_transfer", {"area": area, "month": period,
                                                            "cdp_url": "http://127.0.0.1:9222"}, created_by=created_by)
        messages.append(f"✅ 各區固定費用／{area}：已排入富邦匯款（{task.get('task_id', '')}），請在富邦核對後按確認")
    if remit_row:
        run_fixed_amount_entries(remit_row, period, messages, runners.get("fixed_amount"))
    mail_row = by_key.get("fixed_mail")
    if mail_row:
        from tools.finance_management.taipei_fixed_expense import submit_taipei_fixed_expenses

        try:
            res = runners.get("fixed_mail", submit_taipei_fixed_expenses)(
                period, run_type="月初整合執行", only=set(mail_row.get("mail_items") or []))
            messages.append(f"✅ {mail_row['label']}：新增 {res['rows_added']} 筆" +
                            (f"；⚠️ {'；'.join(res['errors'])}" if res.get("errors") else ""))
        except Exception as exc:
            messages.append(f"❌ {mail_row['label']}：{str(exc)[:200]}")
    for key in ("fubon", "yuanta"):
        row = by_key.get(key)
        for area in (row or {}).get("todo", []):
            params = {"start_from": "sheet", "end_date": datetime.now(TW_TZ).strftime("%Y-%m-%d"), "area": area,
                      "cdp_url": "http://127.0.0.1:9222"}
            if key == "fubon":
                params["resume"] = "download"
            task = create_task(row["agent_action"], params, created_by=created_by)
            messages.append(f"✅ {row['label']}／{area}：已排入本機 Agent（{task.get('task_id', '')}）")
    for area in by_key.get("pdf", {}).get("todo", []):
        task = create_task("cetustek.paper_invoice_pdf", {"area": area, "month": period, "upload": True,
                                                          "cdp_url": "http://127.0.0.1:9222"}, created_by=created_by)
        messages.append(f"✅ 發票PDF／{area}：已排入本機 Agent（{task.get('task_id', '')}），要輸入鯨躍驗證碼")
    newebpay_queued = False
    for part, areas in newebpay_plan(by_key):
        # 勾哪一邊就只跑哪一邊（兩個都勾＝同一次登入一起做）；只跑沒完成的地區，每區登入一次
        task = create_task("newebpay.month_close", {"period": period, "areas": areas, "part": part,
                                                    "cdp_url": "http://127.0.0.1:9222"}, created_by=created_by)
        label = "藍新收退款＋發票＋帳務" if part == "all" else "＋".join(NEWEBPAY_PART_LABELS[p] for p in part.split(","))
        messages.append(f"✅ {label}／{'、'.join(areas)}：已排入本機 Agent（{task.get('task_id', '')}）")
        newebpay_queued = True
    if "cash_gap" in by_key:
        if newebpay_queued and "cash_gap" not in steps:
            steps.append("cash_gap")  # 本機 Agent 依序執行：藍新做完才算現金缺口
        else:
            code = runners.get("cash_gap", lambda p: msb._run_step("cash_gap", p, ""))(period)
            messages.append("✅ 現金缺口：已重新試算" if code == 0 else "❌ 現金缺口：試算失敗")
    if steps:
        task = msb.queue_steps(period, steps, create_task, created_by=created_by, log=log)
        labels = "→".join(msb.STEPS[s][0] for s in msb.STEP_ORDER if s in steps)
        messages.append(f"✅ {labels}：已排入本機 Agent（{(task or {}).get('task_id', '')}），要到 Mac 輸入驗證碼")
    for message in messages:
        log(message)
    return messages


# ── 排程：提醒＋自動補做 ───────────────────────────────

REMINDER_PREFIX = "月初工作未完成"
AUTO_MAX_ATTEMPTS = 2  # 儲值金彙整自動補做最多試 2 次，避免每小時一直失敗重跑


def problems(rows: list[dict], hour: int = 23, start_hour: int = MONTH_START_QUEUE_HOUR) -> list[dict]:
    """排程要提醒的列：沒完成、會提醒；月初整合執行排入（start_hour）前不看藍新／鯨躍等 Agent 項目（還沒排入）。"""
    return [r for r in rows if not r["done"] and r["remind"] and r.get("remind_todo", r["todo"])
            and (hour >= start_hour or r["key"] not in AGENT_ROW_KEYS)]


def build_reminder(day: date, now: datetime, todo: list[dict]) -> tuple[str, str]:
    lines = [f"{now:%Y/%m/%d %H:%M} 檢查，{len(todo)} 個功能還沒完成：", ""]
    lines += [f"・{r['label']}：未完成：" + "、".join(f"{a}{r['cells'][a][0]}" for a in r.get("remind_todo", r["todo"]))
              for r in todo]
    lines += ["", f"處理方式：{PAGE}", "",
              "1 日每小時會再檢查一次（時段依主控表「排程設定」），行事曆只留最新一則；全部完成後提醒會自動刪除。"]
    return f"{REMINDER_PREFIX} {len(todo)} 項（{day:%m/%d}）", "\n".join(lines)


def clear_reminders(day: date, log: Callable[[str], None] = print) -> int:
    """刪掉 day 當天之前建的「月初工作未完成」提醒（只留最新一則／全部完成就全刪）。"""
    from tools.orders_system import calendar_notify

    service, calendar_id = calendar_notify.calendar_for(REMIND_CALENDAR_ID)
    start = datetime.combine(day, datetime.min.time(), tzinfo=TW_TZ)
    events = service.events().list(calendarId=calendar_id, timeMin=start.isoformat(),
                                   timeMax=(start + timedelta(days=2)).isoformat(), q=REMINDER_PREFIX,
                                   singleEvents=True, maxResults=100).execute().get("items", [])
    removed = 0
    for event in events:
        if str(event.get("summary", "")).startswith(REMINDER_PREFIX):
            service.events().delete(calendarId=calendar_id, eventId=event["id"]).execute()
            removed += 1
    if removed:
        log(f"已刪除 {removed} 則之前的月初提醒")
    return removed


def _attempts_path(day: date) -> Path:
    return LOG_ROOT / day.strftime("%Y%m%d") / "finance_vip_full_pipeline.json"


def read_attempts(day: date) -> int:
    try:
        return int(json.loads(_attempts_path(day).read_text(encoding="utf-8")).get("auto_attempts", 0) or 0)
    except (OSError, ValueError, AttributeError):
        return 0


def write_attempts(day: date, status: str, attempts: int) -> None:
    """寫進 logs/YYYYMMDD/（workflow 會 commit），下一次檢查才知道已經自動試過幾次。"""
    path = _attempts_path(day)
    path.parent.mkdir(parents=True, exist_ok=True)
    now_text = datetime.now(TW_TZ).strftime("%Y-%m-%d %H:%M:%S")
    path.write_text(json.dumps({"job_name": "finance_vip_full_pipeline", "status": status,
                                "exit_code": 0 if status == "success" else 1, "finished_at": now_text,
                                "auto_attempts": attempts}, ensure_ascii=False), encoding="utf-8")


def auto_fix(day: date, rows: list[dict], log: Callable[[str], None] = print, run_vip=None, submit_fixed=None) -> list[str]:
    """不用人工的直接補做：固定費用直接新增；儲值金結算／預收都完成但儲值金彙整沒完成 → 直接跑（最多 2 次）。"""
    done = []
    by_key = {r["key"]: r for r in rows}
    fixed = by_key.get("fixed")
    if fixed and fixed.get("runnable") and fixed.get("items"):
        if submit_fixed is None:
            from tools.finance_management.fixed_expense_batch import submit as submit_fixed
        try:
            added = submit_fixed(fixed["items"], run_type="月初檢查自動補做", log=log)
            done.append("固定費用：" + "、".join(f"{a} 新增 {n} 筆" for a, n in added.items()))
        except Exception as exc:
            log(f"❌ 固定費用自動補做失敗：{exc}")
    vip = by_key.get(VIP_KEY)
    sources_ok = all(by_key.get(k, {}).get("done") for k in ("stored_value_settlement", "stored_value_prepaid"))
    if vip and not vip["done"] and sources_ok:
        attempts = read_attempts(day)
        if attempts >= AUTO_MAX_ATTEMPTS:
            log(f"儲值金彙整已自動補做 {attempts} 次都失敗，改提醒人工處理")
        else:
            if run_vip is None:
                from tools.scheduled_finance.runner import run_vip_full_pipeline as run_vip
            log("===== 自動補做：儲值金彙整（完整流程） =====")
            try:
                code = run_vip(day)
            except Exception as exc:
                log(f"❌ 儲值金彙整失敗：{exc}")
                code = 1
            write_attempts(day, "success" if code == 0 else "failed", attempts + 1)
            done.append("儲值金彙整：" + ("完成" if code == 0 else "失敗"))
    return done


def check(now: Optional[datetime] = None, log: Callable[[str], None] = print) -> list[dict]:
    now = now or datetime.now(TW_TZ)
    rows = collect_rows(now.date(), log=log)
    fixed_up = auto_fix(now.date(), rows, log=log)
    if fixed_up:  # 有補做才重新盤點（少讀一輪，避免 429）
        log("自動補做：" + "；".join(fixed_up))
        rows = collect_rows(now.date(), log=log)
    todo = problems(rows, now.hour, queue_hour(log=log))
    try:
        clear_reminders(now.date(), log=log)
    except Exception as exc:
        log(f"⚠️ 刪除之前的月初提醒失敗：{exc}")
    if not todo:
        log("月初工作全部完成，不建提醒 🎉")
        return []
    title, body = build_reminder(now.date(), now, todo)
    log(title + "\n" + body)
    from tools.orders_system import calendar_notify

    # 開始時間留 30 分鐘前導，Google 的提醒推播才排得進去（20、10 分鐘前各跳一次）
    event = calendar_notify.create_notify_event(summary=title, description=body, start=now + timedelta(minutes=30),
                                                calendar_id=REMIND_CALENDAR_ID, attendee="", reminder_minutes=[20, 10])
    log(f"已在 {(event or {}).get('_calendar_id', REMIND_CALENDAR_ID)} 行事曆建提醒")
    return todo
