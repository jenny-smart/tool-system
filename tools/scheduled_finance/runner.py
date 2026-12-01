"""每月財務排程（雲端，scheduled_finance.yml）。

執行時間不寫在這裡：一律在主控表「排程設定」分頁設定（功能代號＝target），
由 Cloud Schedule Router 依時段派送。預設值見 tools/scheduling/schedule_settings.py。

target：
  fixed_expense           固定費用：台北當月租金／管理費、台中單月當月＋下月租金
  fixed_expense_mail      台北查信（AWS／震旦／眾點／台灣連線），期別＝上個月；最後一次（10 日）還缺就建提醒
  fixed_expense_remit     【整合執行】各區固定費用匯款：台中／桃園／新竹看行銷總表、學院 47911 固定，
                          排入 Mac 富邦匯款給台北；台中單月另外檢查台中固定費用請款
                          （2026-11-09 Jenny：排程不跑高雄，高雄到 Tools App 手動勾選執行）
  vip_full_pipeline       【儲值金】完整流程（上個月）
  revenue_reconcile       四區財報營收 ⑥–⑩（1 日每 30 分鐘檢查：藍新收退款、鯨躍發票好了才跑，已完成不重跑）
  deposit_report          工具包押金：前月（覆蓋）＋當月統計 → 依統計月份打勾 → 比對異常 → 比對 Y／B1
  review_monthly          年度review：年度預估合計欄公式（AA／AB）＋欄位顯示（期別以前只看預估）
  month_start_queue_early 凌晨排入 Mac：鯨躍發票（下載＋紙本／中獎＋台中統編PDF）、藍新收退款＋帳務 → 全區現金缺口
  month_start_queue       09:00 排入 Mac：藍新手續費發票（號碼＋金額，藍新約 08:00 才開）→ 有排發票就重算現金缺口
  cash_gap_check          全區現金缺口 → 預收款金額 → 貼 review「現金缺口」區塊 → 列出還沒有數字的項目
  cash_gap_followup       同上（2～10 日重算；上游晚做的數字會補進來），還缺就建提醒
  month_start_check       月初檢查
  month_mid_check         每月 5 日／10 日：台北固定費用（眾點／震旦行／Amazon）查信、各區固定費用（高雄及學院分錄＋盤點）
  accounting_reminder     會計事務所費用確認提醒
  mof_serial              鯨躍字軌（下個月要用的那期，雙月 18 日執行）：盤點各區是否已配號 → 排入財政部登入＋完整流程，提醒登入
  mof_serial_check        字軌未完成提醒
  monthly_checklist       月度盤點：更新主控表「月度盤點」分頁，過期沒做完的合併成一則提醒
  其他：month_start（排入＋檢查）、cash_gap、prepaid_amount

手動：python -m tools.scheduled_finance.runner <target> [--date YYYY-MM-DD]（--date 模擬執行日）
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TW_TZ = ZoneInfo("Asia/Taipei")
TARGETS = ("month_start", "month_start_queue", "month_start_queue_early", "prepaid_amount", "review_monthly", "fixed_expense", "fixed_expense_mail",
           "fixed_expense_remit", "vip_full_pipeline", "cash_gap", "cash_gap_check", "cash_gap_followup",
           "revenue_reconcile", "deposit_report", "month_start_check", "accounting_reminder", "mof_serial",
           "mof_serial_check", "monthly_checklist", "month_mid_check")
REMIND_CALENDAR_ID = "jenny@hers.com.tw"


RESULT_MARK = "📋 "  # 結果摘要行：排程記行事曆時只取這些，不貼 log
LOG_TAIL: list[str] = []  # 失敗時把最後幾行放進行事曆提醒


def log(text: str) -> None:
    print(text, flush=True)
    LOG_TAIL.append(str(text))
    del LOG_TAIL[:-40]


def previous_period(today: date) -> str:
    from tools.finance_management.month_start_batch import previous_period as prev

    return prev(today)


# 2026-11-29 Jenny：月初拆兩段。05:00 排藍新發票以外的（鯨躍、藍新收退款＋帳務、現金缺口），
# 09:00 排藍新手續費發票（藍新約 08:00 才開），有排發票就接著重算現金缺口（1 日就有發票金額，不用等 2 日）。
# 都只排還沒完成、也還沒排入（⏳）的地區，已完成的不重複跑。
# 2026-11-29 Jenny：07:00 藍新一次登入做完收退款＋帳務＋發票（或 07:00 後開電腦時開始跑），
# 跑完接著 ⑥–⑩ 金流對帳（雲端 revenue_reconcile 每 30 分鐘檢查，藍新／鯨躍好了就跑）。
EARLY_NEWEBPAY_KEYS = ("newebpay_files", "newebpay_balance", "newebpay_invoice")
CETUSTEK_KEYS = ("paper", "prize", "pdf")
LATE_NEWEBPAY_KEYS = ("newebpay_invoice",)


def _todo_rows(today: date, keys) -> dict:
    """月初盤點表裡這幾列：還沒完成、也還沒排入（⏳）的。"""
    from tools.finance_management import month_start_check as chk

    rows = chk.collect_rows(today, log=log)
    return {r["key"]: r for r in rows if r["key"] in keys and r["todo"] and r["runnable"]}


def _queue_newebpay(today: date, by_key: dict, create_task) -> list[str]:
    from tools.finance_management import month_start_check as chk

    queued = []
    for part, areas in chk.newebpay_plan(by_key):
        task = create_task("newebpay.month_close", {"period": previous_period(today), "areas": areas, "part": part,
                                                    "cdp_url": "http://127.0.0.1:9222"}, created_by="排程系統")
        label = "藍新收退款＋發票＋帳務" if part == "all" else "＋".join(
            chk.NEWEBPAY_PART_LABELS[p] for p in part.split(","))
        queued.append(f"{label}（{'、'.join(areas)}）")
        log(f"已排入：{label}／{'、'.join(areas)} → {task.get('task_id', '')}")
    return queued


def _remind_queued(today: date, queued: list[str], when: str) -> None:
    if not queued:
        return
    try:
        remind(f"【月初整合執行】{previous_period(today)} {when}已排入 Mac，請開機輸入驗證碼",
               "已排入：" + "、".join(queued) + "\n藍新／鯨躍要人工驗證碼，Mac 開機後 Agent 才會執行。",
               "【月初整合執行】")
    except Exception as exc:
        log(f"⚠️ 行事曆提醒失敗：{exc}")


def run_month_start_queue_early(today: date) -> int:
    """07:00：藍新收退款＋帳務＋發票（每區一次登入）、鯨躍發票（下載＋紙本／中獎＋台中統編PDF）→ 全區現金缺口。"""
    from tools.finance_management import month_start_batch as batch
    from tools.local_agent_queue import create_task

    period = previous_period(today)
    by_key = _todo_rows(today, EARLY_NEWEBPAY_KEYS + CETUSTEK_KEYS)
    queued = _queue_newebpay(today, {k: v for k, v in by_key.items() if k in EARLY_NEWEBPAY_KEYS}, create_task)
    if any(k in by_key for k in CETUSTEK_KEYS):
        batch.queue_steps(period, ["cetustek_download"], create_task, created_by="排程系統", log=log)
        queued.append(batch.STEPS["cetustek_download"][0])
    if queued or _todo_rows(today, ("cash_gap",)):
        # 排在藍新帳務後面（本機 Agent 依序執行），才會用到新的藍新帳務金額
        batch.queue_steps(period, ["cash_gap"], create_task, created_by="排程系統", log=log)
        queued.append(batch.STEPS["cash_gap"][0])
    if not queued:
        log(f"{period} 藍新、鯨躍、現金缺口都已完成或已排入，不重複排")
    _remind_queued(today, queued, "07:00 ")
    return 0


def run_month_start_queue(today: date) -> int:
    """09:00：07:00 那次還沒有手續費發票的地區補查（藍新約 08:00 才開）→ 有補查就接著重算現金缺口。"""
    from tools.finance_management import month_start_batch as batch
    from tools.local_agent_queue import create_task

    period = previous_period(today)
    queued = _queue_newebpay(today, _todo_rows(today, LATE_NEWEBPAY_KEYS), create_task)
    if queued or _todo_rows(today, ("cash_gap",)):
        batch.queue_steps(period, ["cash_gap"], create_task, created_by="排程系統", log=log)
        queued.append(batch.STEPS["cash_gap"][0])
    else:
        log(f"{period} 藍新發票、現金缺口都已完成或已排入，不重複排")
    _remind_queued(today, queued, "")
    return 0


def remind(title: str, body: str, prefix: str) -> None:
    """在 Jenny 行事曆建會跳通知的提醒（30 分鐘後開始，提前 20、10 分鐘跳窗）；同一天同開頭的舊提醒會被取代。"""
    from datetime import timedelta

    from tools.orders_system import calendar_notify

    event = calendar_notify.create_notify_event(summary=title, description=body,
                                                start=datetime.now(TW_TZ) + timedelta(minutes=30),
                                                calendar_id=REMIND_CALENDAR_ID, attendee="", reminder_minutes=[20, 10],
                                                replace_prefix=prefix)
    log(f"已在 {(event or {}).get('_calendar_id', REMIND_CALENDAR_ID)} 建立提醒：{title}")


def run_fixed_expense(today: date) -> int:
    """每月 1 日：台北當月租金／管理費、台中單月租金（當月＋下月）。
    台灣連線（2026-12-02 Jenny：記期別月份）改由 5／8／10 日查信及「每月5日／10日」處理。"""
    from tools.finance_management.fixed_expense_batch import auto_submit

    auto_submit(today, log=log)
    return 0


def run_month_mid_check(today: date) -> int:
    """每月 5 日／10 日（2026-12-02 Jenny）：期別＝上個月
    - 台北固定費用（眾點／震旦行／Amazon）：還沒新增的查信新增到請款記錄／台北
    - 各區固定費用：高雄及學院期別單月直接加入台北財報分錄（當月＋次月）；
      台中／桃園／新竹只盤點（10 日由 fixed_expense_remit 排入富邦匯款）
    10 日（當月最後一次）還沒完成的建行事曆提醒。"""
    from tools.finance_management import month_start_check as chk

    day = today.replace(day=1)
    period = previous_period(day)
    rows = chk.collect_mid_rows(day, log=log)
    by_key = {r["key"]: r for r in rows}
    ran = False
    if by_key.get("fixed_mail", {}).get("runnable"):
        chk.run_rows([by_key["fixed_mail"]], day, lambda *a, **k: {}, log=log, created_by="排程系統")
        ran = True
    remit = by_key.get("fixed_remit")
    if remit and any(col in remit["todo"] for col in chk.FIXED_AMOUNT_COLUMNS.values()):
        messages: list[str] = []
        chk.run_fixed_amount_entries(remit, period, messages)
        for message in messages:
            log(message)
        ran = True
    if ran:
        rows = chk.collect_mid_rows(day, log=log)
    todo = [r for r in rows if not r["done"]]
    for row in rows:
        log(f"{row['label']}：{chk.summary_text(row)}")
    if todo and today.day >= 10:
        body = "\n".join(f"・{r['label']}：{chk.summary_text(r)}" for r in todo)
        remind(f"【固定費用】{len(todo)} 項還沒完成", body +
               "\n\n到 Tools App【整合執行】台北固定費用／各區固定費用 處理。", "【固定費用】")
    return 0


def fixed_expense_mail_is_last_run(today: date, rule=None, is_workday=None) -> bool:
    """今天是不是這個月最後一次台北查信：主控表「排程設定」fixed_expense_mail 日期欄的最後一天
    （目前 5,8,10 → 10 日），遇例假日提前時以實際執行的工作日為準（例：2027/1/10 週日 → 1/8 就算最後一次）。"""
    from tools.scheduling.schedule_settings import get_rule, last_target_date

    if is_workday is None:
        from tools.common.tw_holidays import is_workday
    if rule is None:
        rule = get_rule("fixed_expense_mail", log=log)
    last = last_target_date(rule, today, is_workday) if rule else None
    return today >= last if last else today.day >= 10


def run_fixed_expense_mail(today: date) -> int:
    """台北查信（AWS／震旦／眾點／台灣連線）；已新增過的會略過。最後一次（見 fixed_expense_mail_is_last_run）還有沒查到的就建提醒。"""
    from tools.finance_management.taipei_fixed_expense import MAIL_ITEMS, submit_taipei_fixed_expenses

    period = previous_period(today)
    result = submit_taipei_fixed_expenses(period, run_type="排程", only=set(MAIL_ITEMS))
    for item in result["items"]:
        log(f"{item['label']}：{item['status']}" + (f"（{item['amount']}）" if item["amount"] is not None else ""))
    last_run = fixed_expense_mail_is_last_run(today)
    if result["errors"] and last_run:
        remind(f"【固定費用】台北查信還有 {len(result['errors'])} 項沒查到",
               "\n".join(result["errors"]) + "\n\n請確認信件後到 Tools App【財報】台北固定費用請款補做。",
               "【固定費用】台北查信")
    return 1 if result["errors"] and last_run else 0


# 2026-11-09 Jenny：每月 10 日排程的各區固定費用匯款不跑高雄
SCHEDULE_SKIP_AREAS = ("高雄",)


def run_fixed_expense_remit(today: date) -> int:
    """每月 10 日【整合執行】各區固定費用匯款：
    - 台中／桃園／新竹：行銷費用總表第72列有金額、第74列空白；高雄 40000、學院 47911 固定匯給台北（內勤薪資）
      已匯款（第74列有日期或台北財報已有同批分錄）的略過，其餘排入 Mac 富邦匯款（在富邦核對後按確認）或只提醒
    - 台中（單月）：另外檢查台中固定費用請款（租金當月＋隔月、電費）是否已新增到請款記錄；電費要輸入金額，缺就提醒
    期別：匯款＝上個月（費用月份；2026-12-02 Jenny：記帳月份 12 月 → 讀行銷費用總表 2026.11 欄、說明寫 2026.11；
    高雄／學院雙月記帳記上月＋當月）；台中固定費用請款＝當月。"""
    from tools.finance_management.fixed_expense_transfer import remit_status
    from tools.finance_management.monthly_checklist import previous_month
    from tools.finance_management.taichung_fixed_expense import taichung_status
    from tools.scheduling.schedule_settings import MODE_QUEUE, get_mode

    month = today.strftime("%Y%m")
    period = previous_month(month)
    log(f"記帳月份：{month}；匯款費用期別：{period}（上個月）；台中固定費用請款期別：{month}")
    # 高雄／學院（固定金額）由 month_mid_check 直接寫台北財報分錄，這裡只排台中／桃園／新竹的富邦匯款
    status = [s for s in remit_status(period) if s["area"] not in SCHEDULE_SKIP_AREAS and not s.get("fixed")]
    log("排程不跑：" + "、".join(SCHEDULE_SKIP_AREAS))
    ready = [s for s in status if not s["done"]]
    for s in status:
        log(f"{s['area']}：{s['detail']}" + (f"（{s['total']:,}）" if s["total"] else ""))
    lines = [f"匯款期別 {period[:4]}.{period[4:]}"] if ready else []
    lines += [f"{s['area']}：{s['total']:,}（{s['memo']}）" + ("｜學院自己轉帳，收到後寫入台北分錄" if s.get("self_remit") else "")
             for s in ready]
    notes = []
    try:
        tc = taichung_status(month)
        if tc["applicable"] and tc["missing"]:
            notes.append("台中固定費用請款還沒新增：" + "、".join(tc["missing"]) +
                         ("（電費要輸入金額）" if tc["electricity_missing"] else ""))
    except Exception as exc:
        notes.append(f"台中固定費用請款檢查失敗：{exc}")
    for note in notes:
        log("⚠️ " + note)
    if not ready and not notes:
        return 0
    queued = 0
    if ready and get_mode("fixed_expense_remit", MODE_QUEUE) == MODE_QUEUE:
        from tools.local_agent_queue import create_task

        for s in ready:
            if s.get("self_remit") or s.get("entries_only"):  # 學院自己轉帳／已匯只缺分錄：不匯款，只提醒
                continue
            task = create_task("fubon.fixed_expense_transfer",
                               {"area": s["area"], "month": period, "cdp_url": "http://127.0.0.1:9222"},
                               created_by="排程系統")
            queued += 1
            log(f"已排入：{s['area']} 富邦匯款給台北（{task.get('task_id', '')}）")
    title = (f"【固定費用匯款】已排入 {queued} 區富邦匯款，請在富邦核對後按確認" if queued
             else f"【固定費用匯款】{len(ready)} 區待匯款，請確認後執行" if ready
             else "【固定費用匯款】台中固定費用請款待處理")
    body = "\n".join(lines + notes) + "\n\n到 Tools App【整合執行】各區固定費用匯款（每月10日）處理。"
    remind(title, body, "【固定費用匯款】")
    return 0
def run_month_start(today: date) -> int:
    """05:00：排入月初整合執行，再做月初檢查（同時段同 workflow 只能派送一次，所以合併）。
    藍新每月 1 日 08:00 才寄手續費發票，所以不在半夜排。"""
    codes = []
    for name, job in (("月初整合執行排入", run_month_start_queue), ("月初檢查", run_month_start_check)):
        log(f"===== {name} =====")
        try:
            codes.append(job(today))
        except Exception as exc:
            log(f"❌ {name}失敗：{exc}")
            codes.append(1)
    return max(codes)


VIP_NO_SOURCE = 2  # 期別資料夾沒有儲值金結算／預收來源檔


def run_vip_full_pipeline(today: date) -> int:
    from config.vip_config import MASTER_SPREADSHEET_ID, ROOT_FOLDER_ID
    from services.google_auth import get_drive_service, get_gspread_client
    from services.google_drive import DriveService
    from services.google_sheets import SheetsService
    from services.vip_workflow import VipStoredValueWorkflow

    period = previous_period(today)
    log(f"【儲值金】完整流程：期別 {period}")
    workflow = VipStoredValueWorkflow(DriveService(get_drive_service()), SheetsService(get_gspread_client()),
                                      MASTER_SPREADSHEET_ID, ROOT_FOLDER_ID)
    progress = lambda msg, *_args, **_kw: log(str(msg))  # noqa: E731
    failed = False
    steps = [
        lambda: workflow.create_monthly_summary(period),
        lambda: workflow.convert_files(period, area="全區", on_progress=progress),
        lambda: workflow.move_files(period, area="全區", on_progress=progress),
        lambda: workflow.apply_formulas(period, area="全區", on_progress=progress),
    ]
    for step in steps:
        result = step()
        log(f"{result.step}：" + ("、".join(result.messages) or "完成"))
        if result.errors:
            log("❌ " + "；".join(result.errors))
            failed = True
        if any("沒有找到需要轉檔" in m for m in result.messages):
            # 00:10 儲值金結算／00:20 儲值金預收沒產出檔案：後面搬運、套公式沒東西可做
            log("❌ 沒有儲值金結算／預收來源檔，請確認 00:10、00:20 月排程有成功，補跑後再手動執行完整流程")
            return VIP_NO_SOURCE
        if failed:
            return 1
    # 彙整完成 → VIP總表 O3:U10 貼到 review「現金缺口」該月欄位
    from tools.finance_management.review_monthly import paste_to_review

    paste_to_review(period, "vip", log=log)
    return 0


def run_cash_gap(today: date) -> int:
    from tools.finance_management.month_start_batch import _run_step

    return _run_step("cash_gap", previous_period(today), "")


# 現金缺口要靠其他功能先做完才有數字的項目（0 或錯誤＝可能還沒做）
CASH_GAP_WATCH = ("富邦餘額", "元大餘額", "行銷費用(廣告)", "總營收", "營業稅", "藍新發票金額")


def cash_gap_missing() -> list[str]:
    """讀主控表「現金缺口試算」，列出還是 0、空白或錯誤的項目。"""
    from tools.common.config_loader import get_master_spreadsheet_id, get_sheets_service
    from tools.finance_management.cash_gap import CASH_GAP_SHEET_NAME
    from tools.finance_management.review_monthly import AREAS

    values = get_sheets_service().spreadsheets().values().get(
        spreadsheetId=get_master_spreadsheet_id(), range=f"'{CASH_GAP_SHEET_NAME}'!A1:G30",
        valueRenderOption="UNFORMATTED_VALUE").execute().get("values", [])
    header = [str(v).strip() for v in (values[0] if values else [])]
    missing = []
    for row in values[2:]:
        label = str(row[0]).strip() if row else ""
        if label not in CASH_GAP_WATCH:
            continue
        empty = []
        for area in AREAS:
            if area not in header:
                continue
            value = row[header.index(area)] if header.index(area) < len(row) else ""
            if isinstance(value, str) or not value:
                empty.append(area)
        if empty:
            missing.append(f"{label}：{'、'.join(empty)}")
    return missing


def run_cash_gap_followup(today: date) -> int:
    """現金缺口 → 預收款金額 → 貼 review「現金缺口」區塊（儲值金＋現金缺口）→ 檢查還沒有數字的項目。
    上游（行銷、營收總表→財報、藍新、富邦／元大明細）晚幾天才做時，2～10 日這裡會重算並補進 review。"""
    from tools.finance_management.review_monthly import paste_to_review

    period = previous_period(today)
    codes = []
    for name, job in (("現金缺口", run_cash_gap), ("預收款金額", run_prepaid_amount)):
        log(f"===== {name} =====")
        try:
            codes.append(job(today))
        except Exception as exc:
            log(f"❌ {name}失敗：{exc}")
            codes.append(1)
    log("===== review 現金缺口區塊 =====")
    paste_to_review(period, "all", log=log)  # 預收款金額寫完再貼一次；儲值金彙整還沒完成時只貼現金缺口
    try:
        missing = cash_gap_missing()
    except Exception as exc:
        missing = [f"讀取現金缺口試算失敗：{exc}"]
    if missing:
        log("⚠️ 現金缺口還沒有數字（0／錯誤）：" + "；".join(missing))
        if today.day <= 10:
            remind(f"【現金缺口】{period[:4]}/{period[4:]} 還有 {len(missing)} 項沒有數字",
                   "\n".join(missing) + "\n\n常見原因：行銷費用、營收總表→財報（總營收→2%／營業稅）、藍新發票、"
                   "富邦／元大明細還沒做。做完後 2～10 日排程會自動重算並更新 review；也可到 Tools App 手動執行"
                   "「All財報現金缺口＋預收款金額」。", "【現金缺口】")
    else:
        log("✅ 現金缺口各項都有數字")
    return max(codes) if codes else 0


def run_month_start_check(today: date) -> int:
    """月初檢查：沒完成的項目在 Jenny 行事曆建會跳通知的提醒（只提醒，不重跑）。"""
    from tools.finance_management.month_start_check import check

    now = datetime.now(TW_TZ)
    if today != now.date():
        now = datetime.combine(today, now.time(), tzinfo=TW_TZ)
    check(now, log=log)
    return 0


def _now() -> datetime:
    return datetime.now(TW_TZ)


def run_revenue_reconcile(today: date) -> int:
    """1 日 07:30～19:30 每 30 分鐘：⑥–⑩ 金流對帳彙總＋檢核（四區），不搬營收總表、不貼財報。
    要等該區藍新收退款、鯨躍發票（紙本更新）都在 1 日以後完成才跑；已完成的地區不重跑。"""
    from tools.finance_management import month_start_check as chk
    from tools.finance_management import revenue_batch as batch

    period = previous_period(today) + "-2"
    rows = {r["key"]: r for r in chk.collect_rows(today, log=log)}
    todo = [a for a in rows.get("revenue_cash_flow", {}).get("todo", []) if a in batch.RECONCILE_AREAS]
    if not todo:
        log(f"{period} ⑥–⑩ 金流對帳都已完成，不重跑")
        return 0
    def status(key: str, area: str) -> str:
        return rows.get(key, {}).get("cells", {}).get(area, ("",))[0]

    def ready(area: str) -> bool:
        # ⑦⑧ 要藍新收退款、鯨躍紙本；⑨ 要月底 ATM：富邦明細到月底（沒有這個帳戶的不用等），
        # 而且 1 日 09:00 以後（08:00 富邦明細下載、ATM 工作表同步之後）
        # （富邦明細只有台北／台中由 Mac 下載，其他地區由各區自己更新，不擋）
        paper_row = rows.get("paper", {})
        paper = (paper_row.get("paper_cells") or paper_row.get("cells", {})).get(area, ("",))[0]  # 只看紙本更新
        return (status("newebpay_files", area) == chk.OK and paper == chk.OK
                and (area not in chk.AGENT_STATEMENT_AREAS or status("fubon", area) in (chk.OK, chk.NA)))
    now = _now()
    if now.date() == today and (now.hour, now.minute) < chk.ATM_READY:
        log(f"⏳ {chk.ATM_READY[0]:02d}:00 前月底 ATM 還沒齊（08:00 富邦明細下載＋ATM 工作表同步），先不跑")
        return 0
    areas = [a for a in todo if ready(a)]
    waiting = [a for a in todo if a not in areas]
    if waiting:
        log(f"⏳ {'、'.join(waiting)}：藍新收退款、鯨躍發票或富邦明細（月底 ATM）還沒完成，等下一次檢查再跑")
    if not areas:
        return 0
    failures = batch.run(period, areas, batch.expand_groups(["cash_flow"]), log=log)
    return 1 if failures else 0


def run_prepaid_amount(today: date) -> int:
    """預收款金額（藍新ATM／信用卡／ATM／家電／水洗服務金額），各區寫進「現金缺口試算」下方。"""
    import time

    from tools.prepaid_amount.prepaid_amount import CITIES, run

    failed = 0
    for i, city in enumerate(CITIES):
        if i:
            time.sleep(3)
        try:
            log(run(city, previous_period(today)))
        except Exception as exc:
            failed += 1
            log(f"❌ {city} 預收款金額失敗：{exc}")
    return 1 if failed else 0


def run_review_monthly(today: date) -> int:
    """年度review：年度預估合計欄（AA／AB）公式調整到上個月預估、欄位顯示（期別以前只看預估）。"""
    from tools.finance_management.review_monthly import run_all

    failures = run_all(previous_period(today), log=log)
    if failures:
        remind("【年度review】每月整理有失敗", "\n".join(failures), "【年度review】")
    return 1 if failures else 0


def run_cash_gap_check(today: date) -> int:
    """1 日：全區現金缺口 → 預收款金額 → review 現金缺口區塊 → 檢查還沒有數字的項目。"""
    return run_cash_gap_followup(today)


def run_deposit_report(today: date) -> int:
    """工具包押金財報（台北、台中）：前月覆蓋＋當月統計 → 依統計月份打勾 → 比對異常 → Y／B1。"""
    from tools.finance_management.deposit_report import run_monthly

    problems = []
    for area in ("台北", "台中"):
        try:
            problems.extend(run_monthly(area, today, log=log))
        except Exception as exc:
            problems.append(f"{area} 失敗：{exc}")
            log(f"❌ {area} 工具包押金失敗：{exc}")
    if problems:  # 2026-12-01 Jenny：改成 Mac 跳視窗（按已處理就不再跳），不建行事曆
        from tools.scheduling import alerts

        alerts.add("deposit_report", f"【工具包押金】{len(problems)} 項要確認", "\n".join(problems), log=log)
    return 1 if any("失敗" in p for p in problems) else 0


MOF_SKIP_AREAS = ("高雄",)  # 跟新竹同一個鯨躍帳號
MOF_ALLOCATE_FUNCTION = "電子發票字軌號碼配號"


def mof_target(today: date) -> tuple[str, str, str]:
    """下個月要用的字軌 → (財政部期別 YYYYMM, 鯨躍查詢年份（民國）, 查詢月份 MM-MM)。
    主控表「排程設定」mof_serial 是雙月 18 日、mof_serial_check 是雙月 19–25 日：雙月（例 12/18）→ 下一期（01-02）。
    若排程設定改成每月，單月（例 11/18）→ 本期（11-12，上個月已配號就不會再排入或提醒，等於補做檢查）。"""
    from tools.invoice_center.mof_serial import period_of

    next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    year, label = period_of(next_month)
    return f"{year}{label[:2]}", str(year - 1911), label


def mof_status(today: date) -> tuple[list[str], list[str], str]:
    """回傳 (已配號地區, 未完成地區, 期別顯示)。依「鯨躍字軌匯入配號Log」成功的配號紀錄判斷。"""
    from tools.common.config_loader import get_master_spreadsheet_id, get_sheets_service
    from tools.invoice_center.invoice_archive import SERIAL_LOG_SHEET, ensure_config_sheet

    _period, qyear, qmonth = mof_target(today)
    sheets = get_sheets_service()
    master = get_master_spreadsheet_id()
    areas = [a for a in ensure_config_sheet(sheets, master) if a not in MOF_SKIP_AREAS]
    rows = sheets.spreadsheets().values().get(spreadsheetId=master, range=f"'{SERIAL_LOG_SHEET}'!A:F"
                                              ).execute().get("values", [])
    period_text = f"{qyear} {qmonth}"
    done = {str(r[2]).strip() for r in rows[1:] if len(r) >= 5 and str(r[1]).strip() == MOF_ALLOCATE_FUNCTION
            and str(r[3]).strip() == period_text and "成功" in str(r[4])}
    return [a for a in areas if a in done], [a for a in areas if a not in done], period_text


def run_mof_serial(today: date) -> int:
    """盤點下一期字軌各區是否已配號 → 沒做的排入「財政部登入＋完整流程」（盤點後自動排入）或只提醒。"""
    from tools.scheduling.schedule_settings import MODE_QUEUE, get_mode

    done, todo, period_text = mof_status(today)
    period, qyear, qmonth = mof_target(today)
    log(f"字軌 {period_text}：已完成 {'、'.join(done) or '無'}；未完成 {'、'.join(todo) or '無'}")
    if not todo:
        return 0
    body = (f"期別 {period_text}（財政部 {period}）未完成：{'、'.join(todo)}\n"
            "財政部登入有圖形驗證碼，請在 Mac 的 Chrome 依序登入各區財政部電子發票平台。")
    if get_mode("mof_serial", MODE_QUEUE) == MODE_QUEUE:
        from tools.local_agent_queue import create_task

        for area in todo:
            params = {"area": area, "cdp_url": "http://127.0.0.1:9222"}
            create_task("mofei.login", params, created_by="排程系統")
            task = create_task("cetustek.full_pipeline", dict(params, month=period, qyear=qyear, qmonth=qmonth),
                               created_by="排程系統")
            log(f"已排入：{area} 財政部登入 → 字軌下載＋匯入＋配號（{task.get('task_id', '')}）")
        remind(f"【鯨躍字軌】已排入 {len(todo)} 區，請登入財政部", body, "【鯨躍字軌】")
    else:
        remind(f"【鯨躍字軌】{len(todo)} 區待處理，請確認後執行",
               body + "\n\n請到 Tools App【整合執行】鯨躍字軌完整流程（財政部下載＋匯入＋配號）執行。", "【鯨躍字軌】")
    return 0


def run_monthly_checklist(today: date) -> int:
    from tools.finance_management.monthly_checklist import scheduled_run

    return scheduled_run(today, log=log)


def run_mof_serial_check(today: date) -> int:
    done, todo, period_text = mof_status(today)
    if not todo:
        log(f"字軌 {period_text} 各區都已配號")
        return 0
    remind(f"【鯨躍字軌】{period_text} 還有 {len(todo)} 區未完成", f"未完成：{'、'.join(todo)}（25 日前要完成）\n"
           "請確認 Mac Agent 任務，或到 Tools App【鯨躍發票】完整流程補做。", "【鯨躍字軌】")
    return 0


def run_accounting_reminder(today: date) -> int:
    from tools.finance_management.accounting_fee_batch import remind

    remind(today, log=log)
    return 0


def install_google_retry() -> None:
    """Google 每分鐘讀／寫上限（429）自動等一下再重試。2026-12-01 00:40 儲值金完整流程最後一步寫
    「計算完成時間」撞到寫入上限就整個失敗，沒有貼到 review；排程原本沒裝重試。"""
    try:
        from services.google_api_retry import install_googleapiclient_retry, install_gspread_retry

        install_gspread_retry()
        install_googleapiclient_retry()
    except Exception as exc:
        log(f"⚠️ 無法安裝 Google API 重試：{exc}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="每月財務排程")
    parser.add_argument("target", choices=TARGETS)
    parser.add_argument("--date", default="", help="YYYY-MM-DD，預設今天（台北時間）")
    args = parser.parse_args(argv)
    today = date.fromisoformat(args.date) if args.date else datetime.now(TW_TZ).date()
    log(f"每月財務排程：{args.target}｜執行日 {today}")
    install_google_retry()
    try:
        code = globals()[f"run_{args.target}"](today)
    except Exception:
        import traceback

        log(traceback.format_exc())
        notify_failure(args.target, today)
        raise
    if code:
        notify_failure(args.target, today)
    return code


def job_name(target: str) -> str:
    try:
        from tools.scheduling.schedule_settings import DEFAULT_ROWS

        return next((r[2] for r in DEFAULT_ROWS if r[1] == target), target)
    except Exception:
        return target


def summarize_failure(lines: list[str]) -> list[str]:
    """把 log 整理成「結果」：失敗的項目（短名稱、去重）＋原因，不貼原始 log（2026-12-01 Jenny）。"""
    reasons = []
    text = "\n".join(lines)
    if "429" in text or "Quota exceeded" in text:
        reasons.append("Google 每分鐘讀寫上限（429），已改成自動等一下重試；請補跑一次")
    missing = re.findall(r"No module named '([^']+)'", text)
    errors = re.findall(r"^(\w+(?:Error|Exception)): (.+)$", text, re.M)
    if missing:
        reasons.append(f"雲端少裝 Python 套件 {missing[-1]}（要加進 requirements.txt）")
    elif errors and not reasons:
        reasons.append(f"{errors[-1][0]}：{errors[-1][1][:80]}")
    if "找不到" in text and not reasons:
        reasons.append("找不到來源檔或分頁")
    items = []
    for line in lines:
        if not any(k in line for k in ("❌", "失敗")) or line.startswith((" ", "Traceback", "File ")):
            continue
        short = re.split(r"[：:]\s*[{\[*]|／|APIError|<HttpError", line.replace("❌", "").strip())[0].strip(" ：:")
        short = re.sub(r"\s+", " ", short)[:40]
        if short and short not in items:
            items.append(short)
    return [*(f"原因：{r}" for r in reasons), *(f"失敗：{i}" for i in items[:10])] or ["失敗（詳細見排程 Log）"]


def notify_failure(target: str, today: date) -> None:
    """排程失敗：印「📋 」結果摘要行（失敗項目＋原因），【排程】紀錄只記這幾行、不貼 log，
    晚上的【每日統整】「失敗與警告」會列出來（2026-12-01 Jenny：不另建提醒行事曆）。"""
    lines = [line for line in LOG_TAIL if line.strip()]
    for line in summarize_failure(lines):  # 排程記行事曆（tools/scheduling/calendar_record.py）只取 📋 開頭的結果行
        print(f"{RESULT_MARK}{line}", flush=True)

if __name__ == "__main__":
    sys.exit(main())
