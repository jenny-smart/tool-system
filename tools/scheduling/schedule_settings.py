"""排程設定（主控表「排程設定」分頁）：每個功能一列，各自設定時間、頻率、日期、遇例假日、執行方式。

cron-job.org 每 10 分鐘叫一次 Cloud Schedule Router（scripts/cloud_schedule.py），Router 讀這張表，
判斷這個時段有哪些功能要跑，派送對應的 GitHub workflow。改時間只要改 Sheet，不用改程式或 cron-job.org。
讀不到 Sheet（權限、網路）時退回本檔的 DEFAULT_RULES，並在 Router log 裡警告。

欄位（第 1 列標題，第 2 列起每列一個功能）：
  A 啟用        TRUE／FALSE（勾選框）
  B 功能代號    固定代號，對應 FUNCTIONS（不要改）
  C 功能名稱    顯示用
  D 時間        HH:MM，多個用逗號（08:00,11:00,16:30）；區間＋每小時：04:00~23:00 每小時
                時間要是 10 分鐘的倍數（Router 每 10 分鐘一次）
  E 頻率        每日／每週／每月／單月／雙月／每年
  F 日期／星期  每週：一,二,…,日；每月：1,5,10、18-25、月底；每年：12/25、12/25-12/31（月/日）
  G 遇例假日    照跑／略過（例假日不跑）／提前（每月的日期、每週的星期遇例假日改到前一個工作日）
  H 執行方式    直接執行／盤點後自動排入／盤點後等確認（只盤點＋行事曆提醒，你確認後到 Tools App 執行）
  I 備註
  J 系統名稱    功能屬於哪個系統（tool-system／order-system／investment-system／salary-system／op-system），程式自動填，顯示用
  J 欄之後是你自己加的欄位（程式限制、排在這個時段的原因…），程式不讀也不寫。
  「完成記行事曆」TRUE／FALSE：依標題找欄位（不固定在哪一欄）；分頁沒有這欄時加在最後一個有標題的欄位後面。
                Router 派送的這個功能跑完後，在 jenny@hers.com.tw 行事曆留一則紀錄（功能名稱、成功／失敗、
                執行內容摘要、備註、GitHub 連結；不跳提醒）。空白＝預設：一天只跑幾次的功能 TRUE；
                時間是「每 N 分鐘／每小時」的高頻功能 FALSE（避免洗版）。見 tools/scheduling/calendar_record.py

功能也可以派送到其他 repo 的 workflow（例如 order-system 的週末提醒、investment-system 的
月底轉值），見 EXTERNAL_DISPATCH_TOKENS。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Callable, Iterable, Optional

SHEET_NAME = "排程設定"
HEADER = ["啟用", "功能代號", "功能名稱", "時間", "頻率", "日期／星期", "遇例假日", "執行方式", "備註", "系統名稱"]
SYSTEM_COL = "J"  # 系統名稱欄（前面各欄位置不變）
# 完成記行事曆欄（2026-11-16 Jenny：排程完成都記 jenny@hers.com.tw 行事曆）。
# 依標題找欄位：J 欄之後 Jenny 自己加了「程式限制」「排在這個時段的原因」等欄，不能用固定欄位。
RECORD_HEADER = "完成記行事曆"


def col_letter(index: int) -> str:
    """0 起算的欄位序號 → A1 欄名（0→A、10→K、26→AA）。"""
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def record_col_index(header_row: list) -> tuple[int, bool]:
    """(「完成記行事曆」欄的序號, 是否已存在)。沒有這欄時用最後一個有標題的欄位之後那一欄（不蓋掉任何既有欄位）。"""
    cells = [str(c).strip() for c in header_row]
    if RECORD_HEADER in cells:
        return cells.index(RECORD_HEADER), True
    last = max((i for i, c in enumerate(cells) if c), default=len(HEADER) - 1)
    return max(last + 1, len(HEADER)), False
THIS_SYSTEM = "tool-system"

MODE_DIRECT = "直接執行"
MODE_QUEUE = "盤點後自動排入"
MODE_CONFIRM = "盤點後等確認"
MODES = (MODE_DIRECT, MODE_QUEUE, MODE_CONFIRM)

HOLIDAY_RUN, HOLIDAY_SKIP, HOLIDAY_EARLIER = "照跑", "略過", "提前"
WEEKDAYS = "一二三四五六日"


def _prev_period(when: datetime) -> str:
    return (when.replace(day=1) - timedelta(days=1)).strftime("%Y%m")


def _half_period(when: datetime) -> str:
    """執行日的半月期別：1～15 日 → YYYYMM-1，16 日起 → YYYYMM-2（同 salary-system 的 get_auto_period）。"""
    return when.strftime("%Y%m") + ("-1" if when.day <= 15 else "-2")


# 功能代號 → (workflow 檔, 參數)。參數是 dict 或 when→dict 的函式（期別依執行日算）。
FUNCTIONS: dict[str, tuple[str, object]] = {
    # 日排程
    "schedule_report": ("scheduled_daily.yml", {"target": "schedule_report"}),
    "staff_schedule": ("scheduled_daily.yml", {"target": "staff_schedule"}),
    "orders_report": ("scheduled_daily.yml", {"target": "orders_report"}),
    "staff_info": ("scheduled_daily.yml", {"target": "staff_info"}),
    "notify": ("scheduled_daily.yml", {"target": "notify"}),
    "month_end_cleanup": ("scheduled_daily.yml", {"target": "month_end_cleanup"}),
    # 2026-12-03 Jenny：月底最後一天 19:00 再抓一次訂單、19:20 重寫訂單資料／專員訂單，
    # 讓當天才改的專員／時數進到「專員訂單」（隔月 1 日的即時試算靠它算上個月最後一天）；要在 22:00 月底清理之前
    "orders_report_month_end": ("scheduled_daily.yml", {"target": "orders_report"}),
    "field_orders_month_end": ("scheduled_field.yml", {"target": "field_orders"}),
    "field_all": ("scheduled_field.yml", {"target": "field_all"}),
    "field_roster": ("scheduled_field.yml", {"target": "field_roster"}),
    "field_raise": ("scheduled_field.yml", {"target": "field_raise"}),
    "field_claim_review": ("scheduled_field.yml", {"target": "field_claim_review"}),
    "field_trainee_fee": ("scheduled_field.yml", {"target": "field_trainee_fee"}),
    "service_all": ("scheduled_service.yml", {"target": "service_all"}),
    "performance_report": ("performance_report.yml", {}),
    "fubon_statement": ("scheduled_fubon_statement.yml", {}),
    "yuanta_statement": ("scheduled_yuanta_statement.yml", {}),
    # 2026-11-26 Jenny：104 每週數據 → 台北名冊 104統計副表／104統計表（排入 Mac，Agent Chrome 要登入 104）
    "recruit_104_weekly": ("scheduled_recruit_104.yml", {}),
    "gmail_401": ("Scheduled_gmail_401.yml", {}),
    # 2026-12-03 Jenny：ATM 待付款改在 order-system 跑（tool-system 這份是 10/29 舊版，N/O 沒填 清潔／服務費用）
    "atm_unpaid": ("jenny-smart/order-system:atm-unpaid-schedule.yml", {}),
    "atm_match_reconcile": ("jenny-smart/order-system:atm-match-reconcile-schedule.yml", {}),
    # 清潔異動／富邦請款
    "change_order_check": ("scheduled_change_order_check.yml", {"target": "check"}),
    "change_order_scan": ("scheduled_change_order_check.yml", {"target": "batch_scan"}),
    "change_order_fill": ("scheduled_change_order_check.yml", {"target": "fill"}),
    "fubon_pending_check": ("scheduled_fubon_pending_check.yml", {}),
    # 2026-11-29 Jenny：每日 19:00 統整「排程記錄」→「檸檬工作排程」，寫入成功後刪除原始紀錄（原本是 Claude 排程）
    "daily_digest": ("scheduled_daily_digest.yml", {}),
    # 其他 repo 的 workflow：寫成「owner/repo:檔名」，Router 用 EXTERNAL_DISPATCH_TOKENS 對應的 token 派送
    "weekend_reminder": ("jenny-smart/order-system:weekend-reminder-schedule.yml", {}),
    "customer_memo_daily": ("jenny-smart/order-system:customer-memo-schedule.yml", {}),
    # 2026-11-12 Jenny：週末提醒「確認收到」連結的確認結果，同步回追蹤表／內勤工作表單（10:00 起每小時）
    "weekend_reminder_confirm_sync": ("jenny-smart/order-system:weekend-reminder-confirm-sync.yml", {}),
    # 2026-11-12 Jenny：上班日 08:20 儲值金訂單客服備註空白 → 訂購人姓名記入行事曆
    "stored_value_notice_daily": ("jenny-smart/order-system:stored-value-notice-schedule.yml", {}),
    # 2026-11-20 Jenny：每日 12:30、18:00 order-system 排班管理「清空檸檬人」（台北／台中，當月～＋4 個月月底）
    "lemon_ren_clear": ("jenny-smart/order-system:lemon-ren-clear-schedule.yml", {}),
    # 2026-11-20 Jenny：每日 11:00 order-system「檸檬人統計」（台北，明天～＋3 個月月底）→ tpe／jenny 行事曆
    "lemon_ren_count": ("jenny-smart/order-system:lemon-ren-count-schedule.yml", {}),
    # 2026-11-28 Jenny：每日 17:00 order-system「金額期間檢查」（前日 17:00～當日 17:00 成立的訂單）→ 排程行事曆
    "price_period_check": ("jenny-smart/order-system:price-period-check-schedule.yml", {}),
    # 2026-11-21 Jenny：每日 11:10 order-system「記錄未配班人員」（台北，明天起 14 天只剩 1 位未配班的時段）→ 行事曆
    "unassigned_staff_record": ("jenny-smart/order-system:unassigned-staff-record-schedule.yml", {}),
    # 2026-11-22 Jenny：08:30～17:30 每小時 order-system「未配班成立保留單」（區間暫訂 2027/01/22～02/04）
    "unassigned_reserve_create": ("jenny-smart/order-system:unassigned-reserve-schedule.yml", {}),
    # 2026-11-26 Jenny：每年 12/25 起把隔年政府辦公日曆補進 order-system config/taiwan_work_calendar.json
    "work_calendar_yearly": ("jenny-smart/order-system:work-calendar-yearly.yml", {}),
    # 2026-12-02 Jenny：新年度功能盤點表，該切換就切換（年度根目錄、參數設定、ID 總表 K1）
    "new_year_switch": ("new_year_switch.yml", {}),
    # 2026-11-11 Jenny：官網評價不滿意→清潔客訴（07:00）、預約下次服務→評價預約（07:20）
    "rating_complaint_daily": ("jenny-smart/order-system:rating-schedule.yml", {"job": "complaint"}),
    "rating_booking_daily": ("jenny-smart/order-system:rating-schedule.yml", {"job": "booking"}),
    # investment-system（個人投資總帳／總覽）
    "invest_tw_prices": ("jenny-smart/investment-system:tw-stock-prices.yml", {"mode": "auto"}),
    "invest_us_prices_night": ("jenny-smart/investment-system:us-stock-prices.yml", {"mode": "auto"}),
    "invest_us_prices_morning": ("jenny-smart/investment-system:us-stock-prices.yml", {"mode": "auto"}),
    "invest_fund_nav": ("jenny-smart/investment-system:fund-nav.yml", {}),
    "invest_month_end_ledger": ("jenny-smart/investment-system:month-end-ledger.yml", {"mode": "auto"}),
    "invest_keepalive": ("jenny-smart/investment-system:keepalive.yml", {}),
    "invest_snapshot": ("jenny-smart/investment-system:snapshot.yml", {}),
    "invest_stock_radar": ("jenny-smart/investment-system:stock-radar.yml", {}),
    "invest_stock_dividends": ("jenny-smart/investment-system:stock-dividends-from-ledger.yml", {}),
    "invest_night_futures": ("jenny-smart/investment-system:night-futures.yml", {}),
    # salary-system（薪資／承攬期別）：原本由 salary-system 主控表「排程設定」＋GAS Trigger 觸發，2026-11-10 併到這裡
    # region 留空＝workflow 預設五區（台北,台中,桃園,新竹,高雄，不含新北）
    "salary_create_period": ("jenny-smart/salary-system:scheduler.yml",
                             lambda w: {"period": _half_period(w), "region": "", "action": "create_period"}),
    # op-system（業績報表 Streamlit app：op-system.streamlit.app 讀的 dashboard_data）：原本是 op-system 自己的 GitHub cron，
    # 2026-11-17 Jenny：併到這裡的「排程設定」。時間要是 10 分鐘的倍數，原 08:07／18:07／00:15 改成 08:10／18:10／00:20。
    "op_performance_report": ("jenny-smart/op-system:performance-report.yml", {}),
    # 2026-12-03 Jenny：salary-system 即時試算（台北），原本是 salary-system 自己的 GitHub cron（常延遲數小時）
    "salary_live_estimate": ("jenny-smart/salary-system:live-estimate.yml", {}),
    # 月排程
    "half_month_orders_1": ("scheduled_monthly.yml",
                            lambda w: {"target": "half_month_orders_1", "period": w.strftime("%Y%m") + "-1"}),
    "half_month_orders_2": ("scheduled_monthly.yml",
                            lambda w: {"target": "half_month_orders_2", "period": w.strftime("%Y%m") + "-2"}),
    "refund_report": ("scheduled_monthly.yml",
                      lambda w: {"target": "refund_report", "period": w.strftime("%Y%m") + "-2"}),
    "prepaid_report": ("scheduled_monthly.yml",
                       lambda w: {"target": "prepaid_report", "period": _prev_period(w) + "-2"}),
    "stored_value_settlement": ("scheduled_monthly.yml",
                                lambda w: {"target": "stored_value_settlement", "period": _prev_period(w) + "-2"}),
    "stored_value_prepaid": ("scheduled_monthly.yml",
                             lambda w: {"target": "stored_value_prepaid", "period": _prev_period(w) + "-2"}),
    # 財務
    "fixed_expense": ("scheduled_finance.yml", {"target": "fixed_expense"}),
    "fixed_expense_mail": ("scheduled_finance.yml", {"target": "fixed_expense_mail"}),
    "fixed_expense_remit": ("scheduled_finance.yml", {"target": "fixed_expense_remit"}),
    "vip_full_pipeline": ("scheduled_finance.yml", {"target": "vip_full_pipeline"}),
    "revenue_reconcile": ("scheduled_finance.yml", {"target": "revenue_reconcile"}),
    "deposit_report": ("scheduled_finance.yml", {"target": "deposit_report"}),
    "review_monthly": ("scheduled_finance.yml", {"target": "review_monthly"}),
    "month_start_queue": ("scheduled_finance.yml", {"target": "month_start_queue"}),
    "month_start_queue_early": ("scheduled_finance.yml", {"target": "month_start_queue_early"}),
    "cash_gap_check": ("scheduled_finance.yml", {"target": "cash_gap_check"}),
    "cash_gap_followup": ("scheduled_finance.yml", {"target": "cash_gap_followup"}),
    "month_start_check": ("scheduled_finance.yml", {"target": "month_start_check"}),
    "accounting_reminder": ("scheduled_finance.yml", {"target": "accounting_reminder"}),
    "mof_serial": ("scheduled_finance.yml", {"target": "mof_serial"}),
    "mof_serial_check": ("scheduled_finance.yml", {"target": "mof_serial_check"}),
    "monthly_checklist": ("scheduled_finance.yml", {"target": "monthly_checklist"}),
}

# 已停用的功能代號 → 說明（Sheet 裡還有這列時提醒刪除）
RETIRED_KEYS = {
    "invest_month_end": "investment-system 月底固定改用 invest_month_end_ledger（month-end-ledger.yml）",
    "invest_fund_freeze": "investment-system 月底固定改用 invest_month_end_ledger（month-end-ledger.yml）",
    "invest_month_roll": "investment-system 月初切換總覽改用 invest_month_end_ledger（month-end-ledger.yml）",
    "field_roster_raise": "拆成 field_roster（名冊，每月 1、15 日）與 field_raise（調薪，每月 15 日）",
    "fixed_expense_transfer": "改為 fixed_expense_remit【財報】各區固定費用匯款，每月 10 日 04:00",
}

# 預設值：第一次建立「排程設定」分頁時寫進去，讀不到 Sheet 時也用這份。
# (啟用, 代號, 名稱, 時間, 頻率, 日期, 遇例假日, 執行方式, 備註)
DEFAULT_ROWS: list[list] = [
    [True, "performance_report", "業績報表", "00:00,08:00,12:00,18:00", "每日", "", "照跑", MODE_DIRECT, ""],
    [True, "schedule_report", "日排程", "01:00", "每日", "", "照跑", MODE_DIRECT, ""],
    [True, "staff_schedule", "工作人員排班", "01:10", "每日", "", "照跑", MODE_DIRECT, ""],
    [True, "orders_report", "訂單資料", "01:20", "每日", "", "照跑", MODE_DIRECT, ""],
    [True, "staff_info", "工作人員資料", "01:30", "每日", "", "照跑", MODE_DIRECT, ""],
    [True, "field_all", "外場排程", "05:00", "每日", "", "照跑", MODE_DIRECT, ""],
    [True, "field_roster", "【月排程】新增專員名冊（台北／台中）", "06:00", "每月", "1,15", "提前",
     MODE_DIRECT, "期別＝當月；已存在就略過"],
    [True, "field_raise", "【月排程】新增專員調薪（台北／台中）", "06:00", "每月", "15", "提前",
     MODE_DIRECT, "期別＝當月（例 11/15 建 202611）；已存在就略過"],
    [True, "field_claim_review", "【專員請款】請款資料審核（台北／台中）", "06:00", "每月", "15", "提前",
     MODE_DIRECT, "處理 AJ 給付期別空白的列，填當月-1"],
    [True, "field_trainee_fee", "【新訓退款】新訓退訓實境費用（台北／台中）", "06:00", "每週", "五", "照跑",
     MODE_DIRECT, ""],
    [True, "service_all", "客服排程", "05:30", "每日", "", "照跑", MODE_DIRECT, ""],
    [True, "notify", "寄送日排程結果通知", "07:00", "每日", "", "照跑", MODE_DIRECT, ""],
    [True, "fubon_statement", "富邦明細下載（排入 Mac）", "08:00,11:00,16:30", "每日", "", "照跑", MODE_QUEUE,
     "11:00、16:30 例假日由程式略過"],
    [False, "atm_unpaid", "ATM 待付款清單同步（台北／台中）", "06:00~23:00 每30分鐘", "每日", "", "略過", MODE_DIRECT,
     "程式在 order-system（atm-unpaid-schedule.yml）；取代 Mac 的 ATM 本機排程：先移除 Mac launchd 再勾選啟用，避免兩邊同時貼上"],
    # 2026-11-06 Jenny：每日 08:10 跑 ATM 對帳 ② 配對銀行明細＋③ 更新系統對帳
    [True, "atm_match_reconcile", "ATM 對帳 ② 配對銀行明細＋③ 更新系統對帳（台北／台中）", "08:10", "每日", "", "照跑",
     MODE_DIRECT, "程式在 order-system（atm-match-reconcile-schedule.yml）；③ 只處理 T 欄「已配對」且 11/6 後入帳的列"],
    # 2026-11-12 Jenny：清潔異動自檸檬後台補齊缺資料＋ATM 待退款／待收款同步 ATM 工作表；
    # 排在 08:10 ATM 對帳前，新同步的待配對列當天早上就能配對
    [True, "change_order_fill", "清潔異動自後台補齊＋同步 ATM 工作表（五區）", "07:50", "每日", "", "照跑", MODE_DIRECT,
     "只補空白格（ATM 退款 P／Q 除外），不建提醒、不回寫系統；10:00 每日檢查、盤點時也會再補一次"],
    [True, "change_order_check", "清潔異動每日檢查（未備妥建 11:00 提醒）", "10:00", "每日", "", "照跑", MODE_DIRECT, ""],
    [True, "weekend_reminder", "週末／例假日服務提醒（休假前 2 天產生名單）", "11:00", "每日", "", "照跑", MODE_DIRECT,
     "每天檢查；程式依辦公日曆判斷是否為休假前 2 天（一般週四，遇國定假日提前），不是就略過。只寫追蹤表，不發 LINE"],
    # 2026-11-13 Jenny：週末提醒連結確認同步，9:10 起每 30 分鐘到 15:10；程式沒有待確認的提醒就直接結束
    [True, "weekend_reminder_confirm_sync", "週末提醒連結確認同步（回覆狀態寫回追蹤表／內勤工作表單）", "09:10~15:10 每30分鐘", "每日", "",
     "照跑", MODE_DIRECT, "程式在 order-system（weekend-reminder-confirm-sync.yml）；客人點提醒訊息的「確認收到」連結後，"
     "追蹤表改已回覆、內勤工作表單「週末提醒」I 欄空白時填 OK。只想在提醒發送日跑可把頻率改成每週並填星期"],
    # 2026-11-10 Jenny：上班日 10:00 貼客人備註非空白訂單到台北／台中內勤工作表單＋記行事曆
    [True, "customer_memo_daily", "客人備註非空白＋客服備註需註記（VIP 非儲值金／**N- 已非首次）（台北／台中內勤工作表單）", "10:00", "每日", "", "略過", MODE_DIRECT,
     "程式在 order-system（customer-memo-schedule.yml）；區間＝前一上班日 10:00～今天 10:00（訂購時間），"
     "貼到「客人備註」分頁後記 jenny@hers.com.tw 行事曆"],
    # 2026-11-12 Jenny：上班日 08:20 盤點台北／台中儲值金訂單客服備註空白，訂購人姓名記入行事曆
    [True, "stored_value_notice_daily", "儲值金訂單客服備註空白→訂購人姓名記行事曆（台北／台中）", "08:20", "每日", "", "略過",
     MODE_DIRECT, "程式在 order-system（stored-value-notice-schedule.yml）；區間＝前一上班日 08:00～今天 08:00（訂購時間），"
     "待付款＋已付款，記 jenny@hers.com.tw 行事曆"],
    # 2026-11-11 Jenny：上班日 07:00 官網評價服務滿意度非滿意（尚可／不滿意）→ 台北／台中內勤工作表單「清潔客訴」＋記行事曆
    [True, "rating_complaint_daily", "官網評價非滿意→清潔客訴（台北／台中內勤工作表單）", "07:00", "每日", "", "略過", MODE_DIRECT,
     "程式在 order-system（rating-schedule.yml job=complaint）；區間＝前一上班日 07:00～今天 07:00（評價時間），"
     "未登記的才插入，記 jenny@hers.com.tw 行事曆"],
    # 2026-11-11 Jenny：上班日 07:20 有勾預約下次服務的評價 → 「評價預約」主名單後插入＋記行事曆
    [True, "rating_booking_daily", "官網評價預約下次服務→評價預約（台北／台中內勤工作表單）", "07:20", "每日", "", "略過", MODE_DIRECT,
     "程式在 order-system（rating-schedule.yml job=booking）；區間同 07:00，插在主名單最後一筆之後，記行事曆"],
    # 2026-11-20 Jenny：每日 12:30、18:00 清空未配班清單中的檸檬人（= order-system 排班管理 → 清空排班 → 掃描並清空未配班清單）
    [True, "lemon_ren_clear", "清空未配班清單中的檸檬人（台北／台中）", "12:30,18:00", "每日", "", "照跑", MODE_DIRECT,
     "程式在 order-system（lemon-ren-clear-schedule.yml）；只跑台北／台中；清空範圍＝當月 1 日～＋4 個月的月底（例 11 月→隔年 3/31）"],
    # 2026-11-20 Jenny：每日 11:00 檸檬人統計（待換專員進度）→ tpe@lemonclean.com.tw、jenny@lemonclean.com.tw 行事曆
    [True, "lemon_ren_count", "檸檬人統計：待換專員進度（台北）", "11:00", "每日", "", "照跑", MODE_DIRECT,
     "程式在 order-system（lemon-ren-count-schedule.yml）；統計範圍＝明天～＋3 個月的月底；"
     "不含檸檬保留單、未配班、合併訂單（檸檬人勿動）；結果記 tpe@／jenny@lemonclean.com.tw 行事曆"],
    # 2026-11-28 Jenny：每日 17:00 檢查前日 17:00～當日 17:00 成立的訂單金額（改期跨大掃除期間未重算）
    [True, "price_period_check", "金額期間檢查：前日 17:00～當日 17:00 成立的訂單（台北／台中）", "17:00", "每日", "", "照跑", MODE_DIRECT,
     "程式在 order-system（price-period-check-schedule.yml）；只查居家清潔、已付款／待付款；金額剛好是其他期間或平假日價格才列出"
     "（同日其他訂單合計、退款、加收調整後仍不符）；結果記排程行事曆（SCHEDULE_NOTICE_CALENDAR_ID）【金額期間檢查】"],
    # 2026-11-22 Jenny：記錄未配班人員改 08:30～17:30 每小時（原每日 11:10）
    [True, "unassigned_staff_record", "記錄未配班人員：未來 2 週只剩 1 位未配班的時段（台北）", "08:30~17:30 每小時", "每日", "", "照跑", MODE_DIRECT,
     "程式在 order-system（unassigned-staff-record-schedule.yml）；範圍＝明天起 14 天，不含檸檬人、晚上時段；"
     "格式「2026/11/24 下午-1」，記排程行事曆（SCHEDULE_NOTICE_CALENDAR_ID）"],
    # 2026-11-22 Jenny：08:30～17:30 每小時，未配班成立檸檬保留單
    [True, "unassigned_reserve_create", "未配班成立保留單（台北，暫訂 2027/01/22～02/04）", "08:30~17:30 每小時", "每日", "", "照跑", MODE_DIRECT,
     "程式在 order-system（unassigned-reserve-schedule.yml）；有未配班就成立檸檬保留單，同時段合成一張、時數取最短；"
     "區間與停止日在 order-system「未配班檢查 → ① 成立保留單 → ⏰ 自動排程設定」設定（存主控表參數設定）"],
    # 2026-11-26 Jenny：每年 12/25 自動把隔年辦公日曆（國定假日、補班）設定好；已有就不動，抓不到隔天再試
    [True, "work_calendar_yearly", "辦公日曆：補上隔年（政府行政機關辦公日曆表）", "09:00", "每年", "12/25-12/31", "照跑",
     MODE_DIRECT, "程式在 order-system（work-calendar-yearly.yml）；補進 config/taiwan_work_calendar.json 並同步 tool-system；"
     "已有隔年就不動，所以 12/26 以後只是確認"],
    # 2026-12-02 Jenny：每年 1/1～1/5 新年度功能盤點＋自動切換（已切換的不會重複動）
    [True, "new_year_switch", "新年度功能盤點＋自動切換（根目錄／年度參數／ID 總表 K1）", "05:00", "每年", "1/1-1/5", "照跑",
     MODE_DIRECT, "tool-system new_year_switch.yml；三系統功能逐項檢查寫入主控表「{年度}新年度功能盤點」，"
     "年度根目錄可切的列改根目錄、參數設定年度參數改新年度、salary／orders ID 總表新年度 ID 齊全就把 K1 改新年度"],
    # 2026-11-29 Jenny：每日 19:00 每日統整（前一天 19:00～今天 19:00），寫入檸檬工作排程後刪除排程記錄原始紀錄
    [True, "daily_digest", "每日統整（排程記錄 → 檸檬工作排程，寫入後刪除原始紀錄）", "19:00", "每日", "", "照跑", MODE_DIRECT,
     "範圍＝前一天 19:00～今天 19:00；統整寫入成功才刪；行事曆 ID 可用 DAILY_DIGEST_CALENDAR_ID 覆蓋"],
    [True, "change_order_scan", "【整合執行】清潔異動盤點", "09:30", "每週", "二,五", "照跑", MODE_CONFIRM,
     "盤點後等確認：只建提醒；改成盤點後自動排入會直接排給 Mac Agent"],
    [True, "fubon_pending_check", "【整合執行】富邦內部請款盤點", "10:30", "每週", "二,五", "照跑", MODE_CONFIRM,
     "請款記錄／工具包押金退款／清潔用品採購"],
    [True, "orders_report_month_end", "訂單資料（月底補抓）", "19:00", "每月", "月底", "照跑", MODE_DIRECT,
     "月底最後一天當天才改的專員／時數；要在 22:00 月底清理之前"],
    [True, "field_orders_month_end", "外場訂單／專員訂單（月底補寫）", "19:20", "每月", "月底", "照跑", MODE_DIRECT,
     "用 19:00 的訂單重寫訂單資料與專員訂單；隔月 1 日的專員訂單從這份補上個月"],
    [True, "month_end_cleanup", "月底清空日排程來源資料夾", "22:00", "每月", "月底", "照跑", MODE_DIRECT, ""],
    [True, "half_month_orders_1", "上半月訂單", "12:00", "每月", "15", "照跑", MODE_DIRECT, ""],
    [True, "half_month_orders_2", "下半月訂單", "12:00", "每月", "月底", "照跑", MODE_DIRECT, ""],
    [True, "refund_report", "已退款", "18:00", "每月", "月底", "照跑", MODE_DIRECT, ""],
    [True, "prepaid_report", "預收", "00:00", "每月", "1", "照跑", MODE_DIRECT, "期別＝上個月"],
    [True, "stored_value_settlement", "儲值金結算", "00:10", "每月", "1", "照跑", MODE_DIRECT, "期別＝上個月"],
    [True, "stored_value_prepaid", "儲值金預收", "00:20", "每月", "1", "照跑", MODE_DIRECT, "期別＝上個月"],
    [True, "vip_full_pipeline", "【儲值金】完整流程", "01:00", "每月", "1", "照跑", MODE_DIRECT,
     "00:10、00:20 要先產出檔案"],
    [True, "revenue_reconcile", "財報營收 ⑥–⑩ 金流對帳（藍新收退款＋鯨躍發票＋富邦明細完成後）", "09:00~19:30 每30分鐘", "每月", "1",
     "照跑", MODE_DIRECT, "每次先盤點：該區藍新收退款、鯨躍發票、富邦明細（月底 ATM）都完成才跑；"
     "09:00 起（08:00 富邦明細下載＋ATM 工作表同步之後），09:00 前跑的不算完成；已完成的地區不重跑"],
    [True, "deposit_report", "【財報】工具包押金（彙整＋打勾＋比對）", "04:00", "每月", "1", "照跑", MODE_DIRECT,
     "統計月份＝前月（覆蓋）＋當月"],
    [True, "review_monthly", "【財報】年度review（公式＋欄位顯示）", "04:30", "每月", "1", "照跑", MODE_DIRECT,
     "期別＝上個月"],
    [True, "month_start_queue_early", "【整合執行】月初藍新（收退款＋帳務＋發票）＋鯨躍 → 現金缺口（排入 Mac）", "07:00",
     "每月", "1", "照跑", MODE_QUEUE, "藍新每區一次登入做完三項；07:00 後開 Mac 才開始跑；之後 ⑥–⑩ 由 revenue_reconcile 接著跑"],
    [True, "month_start_queue", "【整合執行】月初藍新發票補查＋現金缺口重算（排入 Mac）", "09:00", "每月", "1", "照跑",
     MODE_QUEUE, "07:00 那次還沒有手續費發票的地區補查（藍新約 08:00 才開）；有補查就重算現金缺口"],
    [True, "month_start_check", "月初檢查（沒完成建提醒）", "04:00~23:00 每小時", "每月", "1", "照跑", MODE_DIRECT, ""],
    [True, "fixed_expense", "固定費用：台北租金／管理費、台中單月租金（當月＋次月）", "06:00", "每月", "1", "照跑",
     MODE_DIRECT, ""],
    [True, "cash_gap_check", "全區現金缺口＋預收款金額＋review 現金缺口區塊", "08:30", "每月", "1", "照跑",
     MODE_DIRECT, ""],
    [True, "cash_gap_followup", "現金缺口補算（上游有新數字就重算）＋未完成提醒", "09:00", "每月", "2-10", "照跑",
     MODE_DIRECT, "缺的項目每天提醒到 10 日"],
    [True, "fixed_expense_mail", "【整合執行】台北固定費用（眾點／震旦行／Amazon＋台灣連線查信）", "09:00", "每月", "5,8,10", "提前",
     MODE_DIRECT, ""],
    # 2026-12-02 Jenny：不在凌晨跑、匯款要在 Tools App 勾選才排入
    [True, "fixed_expense_remit", "【整合執行】各區固定費用（高雄及學院分錄＋台中／桃園／新竹匯款提醒）", "10:00", "每月", "10", "提前",
     MODE_DIRECT, "期別＝上個月；高雄及學院期別單月自動寫台北財報分錄；台中／桃園／新竹待匯款只提醒，到 Tools App 勾選富邦匯款"],
    [True, "accounting_reminder", "會計事務所費用確認提醒", "10:00", "單月", "10", "提前", MODE_DIRECT, ""],
    # 2026-11-20 Jenny：改成每雙月 18 日執行（原雙月 20 日；11-11 曾在排程設定改成每月）
    [True, "mof_serial", "【鯨躍發票】財政部字軌下載＋匯入＋配號（下一期）", "10:00", "雙月", "18", "提前", MODE_QUEUE,
     "雙月 18 日做下一期（例如 12 月做隔年 01-02）；需先登入財政部（圖形驗證碼）"],
    [True, "mof_serial_check", "字軌未完成提醒", "09:20", "雙月", "19-25", "照跑", MODE_DIRECT, ""],
    [True, "monthly_checklist", "【整合執行】月度盤點（更新主控表「月度盤點」分頁＋過期提醒）", "17:00", "每日", "", "照跑",
     MODE_DIRECT, "過了應完成日還沒做完的項目合併成一則提醒"],
    [True, "yuanta_statement", "元大明細下載（排入 Mac）", "11:00", "每月", "25", "提前", MODE_QUEUE, ""],
    # 2026-11-26 Jenny：每週五 04:40，遇例假日提前到前一個工作日
    [True, "recruit_104_weekly", "【外場】104 週報 → 台北名冊 104統計副表／104統計表（排入 Mac）", "04:40", "每週", "五", "提前",
     MODE_QUEUE, "Agent Chrome 要登入 104 招募管理；從統計表最後一天補到昨天（提前或漏跑下次自動補齊）"],
    [True, "gmail_401", "Gmail 401 歸檔", "00:00", "每月", "20", "照跑", MODE_DIRECT, ""],
    # investment-system：2026-11-06 Jenny 確認（台股／美股／基金由每 30 分鐘改成每 10 分鐘）
    # 預設不啟用：investment-system 的 workflow 要先能接受 scheduled_slot、tool-system 要有
    # INVESTMENT_SYSTEM_DISPATCH_TOKEN，在「排程設定」勾選啟用，再停用 cron-job.org 的對應工作。
    [False, "invest_tw_prices", "【投資】台股價格", "08:30~14:30 每10分鐘", "每週", "一,二,三,四,五", "照跑",
     MODE_DIRECT, "台股休市日程式自己略過"],
    [False, "invest_us_prices_night", "【投資】美股價格（晚上）", "21:00~23:50 每10分鐘", "每週", "一,二,三,四,五", "照跑",
     MODE_DIRECT, "美股休市時寫入的是前一交易日收盤"],
    [False, "invest_us_prices_morning", "【投資】美股價格（凌晨）", "00:00~06:00 每10分鐘", "每週", "二,三,四,五,六", "照跑",
     MODE_DIRECT, ""],
    [False, "invest_fund_nav", "【投資】基金淨值＋Richart 匯率", "00:00~23:50 每10分鐘", "每日", "", "照跑", MODE_DIRECT,
     "只寫有變的格子"],
    [False, "invest_month_end_ledger", "【投資】總帳月底固定／月初切換總覽", "00:00~23:50 每10分鐘", "每月", "1-10,28-31",
     "照跑", MODE_DIRECT, "程式依日期判斷：月底後等淨值到了就固定，1 日切換總覽"],
    [False, "invest_keepalive", "【投資】App 喚醒", "00:00~23:50 每10分鐘", "每日", "", "照跑", MODE_DIRECT,
     "也觸發依總覽自動確認基金配息"],
    [False, "invest_snapshot", "【投資】資產快照", "08:00,20:00", "每日", "", "照跑", MODE_DIRECT, ""],
    [False, "invest_stock_radar", "【投資】台股雷達", "14:30", "每週", "一,二,三,四,五", "照跑", MODE_DIRECT, ""],
    [False, "invest_stock_dividends", "【投資】台股股利入帳（比對細帳備註）", "00:00~23:50 每10分鐘", "每日", "", "照跑",
     MODE_DIRECT, "掃描除權息公告建立應入帳，再用 YYYY細帳 股利-台股備註確認入帳"],
    [False, "invest_night_futures", "【投資】台指期夜盤", "07:00", "每日", "", "照跑", MODE_DIRECT,
     "夜盤漲跌／量佔比／外資夜盤淨額／四種劇本 → investment-system「台指期夜盤」頁籤；週二至六未公布最多等 20 分鐘"],
    # salary-system：2026-11-10 Jenny，每月 10、25 日的期別排程改由這裡派送（原 salary-system GAS Trigger）。
    # 預設不啟用：tool-system 設好 SALARY_SYSTEM_DISPATCH_TOKEN、salary-system 合併 scheduled_slot 版 scheduler.yml 後，
    # 在「排程設定」勾選啟用，再停用 salary-system 主控表的 GAS Trigger（避免同一天跑兩次）。
    # 2026-11-09 Jenny：時間統一改成 10:00（原 GAS 是 10:00；17:10 是殘留的舊觸發器）。
    [False, "salary_create_period", "【薪資】建立期別資料夾與檔案（五區，不含新北）", "10:00", "每月", "10,25", "照跑",
     MODE_DIRECT, "程式在 salary-system（scheduler.yml）；期別＝執行日的半月（10 日→-1、25 日→-2）"],
    # 預設不啟用：salary-system 合併 scheduled_slot 版 live-estimate.yml（PR #123）後勾選啟用，
    # 再在 salary-system 設 repository variable EXTERNAL_SCHEDULER_ENABLED=true，讓它自己的 cron 略過。
    [False, "salary_live_estimate", "【薪資】即時試算（台北）", "02:40", "每日", "", "照跑", MODE_DIRECT,
     "程式在 salary-system（live-estimate.yml）；接在 02:10 專員訂單之後，結算到前一天"],
    # op-system：2026-11-17 Jenny，業績報表 app（op-system.streamlit.app）的更新排程改由這裡派送（原 op-system 自己的 cron 08:07／18:07／00:15）。
    # 預設不啟用：tool-system 設好 OP_SYSTEM_DISPATCH_TOKEN、op-system 合併 scheduled_slot 版 performance-report.yml 後勾選啟用，
    # 再把 repository variable EXTERNAL_SCHEDULER_ENABLED=true 設在 op-system，讓它自己的 cron 略過（避免同一時段跑兩次）。
    [False, "op_performance_report", "【OP】業績報表更新（op-system app）", "00:20,08:10,18:10", "每日", "", "照跑",
     MODE_DIRECT, "程式在 op-system（performance-report.yml）；原 cron 台北 00:15／08:07／18:07，改成 10 分鐘的倍數"],
]


@dataclass
class Rule:
    enabled: bool
    key: str
    name: str
    times: list[str] = field(default_factory=list)  # HH:MM
    freq: str = "每日"
    days: str = ""
    holiday: str = HOLIDAY_RUN
    mode: str = MODE_DIRECT
    errors: list[str] = field(default_factory=list)
    note: str = ""
    record_calendar: bool = True


_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")
_RANGE_RE = re.compile(r"^(\d{1,2}:\d{2})\s*[~～\-－]\s*(\d{1,2}:\d{2})\s*每\s*(\d*)\s*(小時|分鐘|分)$")


def _hm(text: str) -> Optional[str]:
    m = _TIME_RE.match(text.strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def parse_times(text: str) -> tuple[list[str], list[str]]:
    times, errors = [], []
    for part in re.split(r"[,，、]", str(text or "")):
        part = part.strip()
        if not part:
            continue
        rng = _RANGE_RE.match(part)
        if rng:
            start, end = _hm(rng.group(1)), _hm(rng.group(2))
            step = int(rng.group(3) or 1) * (60 if rng.group(4) == "小時" else 1)
            if not start or not end or step <= 0:
                errors.append(f"時間格式不對：{part}")
                continue
            cur = int(start[:2]) * 60 + int(start[3:])
            stop = int(end[:2]) * 60 + int(end[3:])
            while cur <= stop:
                times.append(f"{cur // 60:02d}:{cur % 60:02d}")
                cur += step
            continue
        hm = _hm(part)
        if hm:
            times.append(hm)
        else:
            errors.append(f"時間格式不對：{part}")
    for t in times:
        if int(t[3:]) % 10:
            errors.append(f"時間要是 10 分鐘的倍數：{t}")
    return sorted(set(times)), errors


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().upper() in ("TRUE", "1", "Y", "YES", "V", "是", "啟用", "✓", "✅")


def default_record_calendar(time_text) -> bool:
    """K 欄空白時的預設：時間欄有「每 N 分鐘／每小時」的高頻功能不記（一天會記幾十則），其他都記。"""
    return "每" not in str(time_text or "")


def parse_row(row: list, record=None) -> Optional[Rule]:
    """row＝A～J；record＝「完成記行事曆」欄的值（None／空白＝依時間欄給預設）。"""
    cells = [row[i] if i < len(row) else "" for i in range(len(HEADER))]
    key = str(cells[1] or "").strip()
    if not key:
        return None
    times, errors = parse_times(cells[3])
    rule = Rule(enabled=_truthy(cells[0]), key=key, name=str(cells[2] or "").strip() or key, times=times,
                freq=str(cells[4] or "").strip() or "每日", days=str(cells[5] or "").strip(),
                holiday=str(cells[6] or "").strip() or HOLIDAY_RUN, mode=str(cells[7] or "").strip() or MODE_DIRECT,
                errors=errors, note=str(cells[8] or "").strip(),
                record_calendar=(_truthy(record) if str(record if record is not None else "").strip()
                                 else default_record_calendar(cells[3])))
    if key in RETIRED_KEYS:
        rule.errors.append(f"這個功能已停用（{RETIRED_KEYS[key]}），請刪除這列")
    elif key not in FUNCTIONS:
        rule.errors.append(f"不認得的功能代號：{key}")
    if rule.freq not in ("每日", "每週", "每月", "單月", "雙月", "每年"):
        rule.errors.append(f"頻率要是 每日／每週／每月／單月／雙月／每年：{rule.freq}")
    elif rule.freq == "每年" and rule.days and not year_dates(rule.days, 2000):
        rule.errors.append(f"每年的日期要寫 月/日，例如 12/25 或 12/25-12/31：{rule.days}")
    if rule.holiday not in (HOLIDAY_RUN, HOLIDAY_SKIP, HOLIDAY_EARLIER):
        rule.errors.append(f"遇例假日要是 照跑／略過／提前：{rule.holiday}")
    if rule.mode not in MODES:
        rule.errors.append(f"執行方式要是 {'／'.join(MODES)}：{rule.mode}")
    if rule.freq != "每日" and not rule.days:
        rule.errors.append("每週／每月要填日期或星期")
    return rule


def default_rules() -> list[Rule]:
    return [r for r in (parse_row(row) for row in DEFAULT_ROWS) if r]


def _last_day(day: date) -> int:
    nxt = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
    return (nxt - timedelta(days=1)).day


def month_days(text: str, day: date) -> list[int]:
    last = _last_day(day)
    result = []
    for part in re.split(r"[,，、]", text or ""):
        part = part.strip()
        if not part:
            continue
        if part in ("月底", "最後一天", "L"):
            result.append(last)
            continue
        m = re.match(r"^(\d{1,2})\s*[-~～－]\s*(\d{1,2})$", part)
        if m:
            result.extend(d for d in range(int(m.group(1)), int(m.group(2)) + 1) if d <= last)
        elif part.isdigit() and int(part) <= last:
            result.append(int(part))
    return sorted(set(result))


def year_dates(text: str, year: int) -> list[date]:
    """每年的日期：「12/25」「12/25-12/31」「12/25-31」，逗號分隔。"""
    result = []
    for part in re.split(r"[,，、]", text or ""):
        m = re.match(r"^\s*(\d{1,2})/(\d{1,2})\s*(?:[-~～－]\s*(?:(\d{1,2})/)?(\d{1,2}))?\s*$", part)
        if not m:
            continue
        try:
            start = date(year, int(m.group(1)), int(m.group(2)))
            end = date(year, int(m.group(3) or m.group(1)), int(m.group(4))) if m.group(4) else start
        except ValueError:
            continue
        while start <= end:
            result.append(start)
            start += timedelta(days=1)
    return sorted(set(result))


def _weekdays(text: str) -> set[int]:
    result = set()
    for ch in str(text or ""):
        if ch in WEEKDAYS:
            result.add(WEEKDAYS.index(ch))
        elif ch == "天":
            result.add(6)
    return result


def previous_workday(day: date, is_workday: Callable[[date], bool]) -> date:
    while not is_workday(day):
        day -= timedelta(days=1)
    return day


def _month_ok(rule: Rule, month: int) -> bool:
    if rule.freq == "單月" and month % 2 == 0:
        return False
    if rule.freq == "雙月" and month % 2 == 1:
        return False
    return True


def target_date(rule: Rule, day: date, is_workday: Callable[[date], bool]) -> Optional[date]:
    """day 要執行時，對應的原訂日期（遇例假日提前時可能是下個月初，例如 11/1 週日 → 10/30 執行、原訂 11/1）。"""
    if rule.freq == "每週" and rule.holiday == HOLIDAY_EARLIER:
        # 2026-11-26 Jenny（104 週報）：每週的星期遇例假日提前到前一個工作日（例：週五國定假日 → 週四）
        weekdays = _weekdays(rule.days)
        for offset in range(14):
            target = day + timedelta(days=offset)
            if target.weekday() in weekdays and previous_workday(target, is_workday) == day:
                return target
        return None
    if rule.freq == "每年":
        if rule.holiday == HOLIDAY_EARLIER:
            for target in year_dates(rule.days, day.year) + year_dates(rule.days, day.year + 1):
                if target >= day and previous_workday(target, is_workday) == day:
                    return target
            return None
        hit = day in year_dates(rule.days, day.year)
        return day if hit and (rule.holiday == HOLIDAY_RUN or is_workday(day)) else None
    if rule.freq in ("每日", "每週"):
        hit = rule.freq == "每日" or day.weekday() in _weekdays(rule.days)
        return day if hit and (rule.holiday == HOLIDAY_RUN or is_workday(day)) else None
    if rule.holiday == HOLIDAY_EARLIER:
        months = [day.replace(day=1)]
        nxt = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
        months.append(nxt)  # 下個月月初的日期遇假日會提前到本月底
        for first in months:
            if not _month_ok(rule, first.month):
                continue
            for d in month_days(rule.days, first):
                target = first.replace(day=d)
                if target >= day and previous_workday(target, is_workday) == day:
                    return target
        return None
    if not _month_ok(rule, day.month):
        return None
    if day.day in month_days(rule.days, day) and (rule.holiday == HOLIDAY_RUN or is_workday(day)):
        return day
    return None


def matches_day(rule: Rule, day: date, is_workday: Callable[[date], bool]) -> bool:
    return target_date(rule, day, is_workday) is not None


def due(rules: Iterable[Rule], when: datetime, is_workday: Callable[[date], bool]) -> list[Rule]:
    hm = when.strftime("%H:%M")
    return [r for r in rules if r.enabled and not r.errors and hm in r.times
            and matches_day(r, when.date(), is_workday)]


# 派送到其他 repo 時用的 token（GitHub Secret 名稱）；token 需要該 repo 的 Actions: Read and write。
EXTERNAL_DISPATCH_TOKENS = {
    "jenny-smart/order-system": "ORDER_SYSTEM_DISPATCH_TOKEN",
    "jenny-smart/investment-system": "INVESTMENT_SYSTEM_DISPATCH_TOKEN",
    "jenny-smart/salary-system": "SALARY_SYSTEM_DISPATCH_TOKEN",
    "jenny-smart/op-system": "OP_SYSTEM_DISPATCH_TOKEN",
}


def split_workflow(workflow: str) -> tuple[str, str]:
    """「owner/repo:檔名」→ (owner/repo, 檔名)；本 repo 的 workflow 回傳 ("", 檔名)。"""
    if ":" in workflow:
        repo, name = workflow.split(":", 1)
        return repo.strip(), name.strip()
    return "", workflow


def system_name(key: str) -> str:
    """功能代號 → 系統名稱（派送到哪個 repo），寫進「排程設定」J 欄。"""
    if key not in FUNCTIONS:
        return ""
    repo, _name = split_workflow(FUNCTIONS[key][0])
    return repo.split("/")[-1] if repo else THIS_SYSTEM


def with_system(row: list) -> list:
    """DEFAULT_ROWS 的一列（A～I）補上 J 系統名稱。"""
    return list(row) + [""] * (9 - len(row)) + [system_name(str(row[1]))]


def with_record(row: list, record_index: int) -> list:
    """DEFAULT_ROWS 的一列補上 J 系統名稱，並在「完成記行事曆」欄填預設值（中間的自訂欄位留 None＝不寫）。"""
    full = with_system(row)
    return full + [None] * (record_index - len(full)) + [default_record_calendar(row[3])]


def dispatch_for(rule: Rule, when: datetime) -> tuple[str, dict]:
    workflow, params = FUNCTIONS[rule.key]
    inputs = params(when) if callable(params) else dict(params)
    return workflow, inputs


# ── 讀寫 Sheet ──────────────────────────────────────

def _service_and_id():
    from tools.common.config_loader import get_master_spreadsheet_id, get_sheets_service

    return get_sheets_service(), get_master_spreadsheet_id()


# 程式改了預設、Sheet 裡還是舊預設（F 日期、G 假日都沒被改過）的列 → 自動換成新預設（可換功能代號）。
# 功能代號: (舊 F, 舊 G, 新功能代號)
OUTDATED_DEFAULTS = {
    # 2026-11-05 Jenny：名冊改 1、15 日，調薪 15 日，請款只有 15 日，遇例假日提前
    "field_roster_raise": ("15", "照跑", "field_roster"),
    "field_claim_review": ("15,月底", "照跑", "field_claim_review"),
    # 2026-11-05 Jenny：各區固定費用匯款（10 日）、台北固定費用查信、會計事務所費用確認遇例假日提前
    "fixed_expense_remit": ("10", "照跑", "fixed_expense_remit"),
    "fixed_expense_mail": ("5,8,10", "照跑", "fixed_expense_mail"),
    "accounting_reminder": ("10", "照跑", "accounting_reminder"),
}


# 程式改了預設時間、Sheet 裡還是舊預設時間的列 → 換成新預設（名稱、時間、模式、說明一起換）。功能代號: 舊 D 時間
OUTDATED_TIMES = {
    # 2026-12-02 Jenny：各區固定費用不在凌晨 4 點跑，匯款要在 Tools App 勾選才排入
    "fixed_expense_remit": "04:00",
}


def _upgrade_outdated_rows(service, spreadsheet_id: str, rows: list[list], log: Callable[[str], None]) -> None:
    """rows＝B2:G 的值（會就地改成新功能代號，讓後面補列時不重複）。"""
    defaults = {row[1]: row for row in DEFAULT_ROWS}
    data = []
    for offset, row in enumerate(rows):
        cells = [str(c).strip() for c in row] + [""] * (6 - len(row))
        key = cells[0]
        if key in OUTDATED_TIMES and cells[2] == OUTDATED_TIMES[key] and key in defaults:
            row_no = offset + 2
            new = defaults[key]
            data.append({"range": f"'{SHEET_NAME}'!C{row_no}:D{row_no}", "values": [new[2:4]]})
            data.append({"range": f"'{SHEET_NAME}'!H{row_no}:I{row_no}", "values": [new[7:9]]})
            log(f"「{SHEET_NAME}」第 {row_no} 列 {key} 時間改成新預設：{new[3]}（{new[7]}）")
        if key not in OUTDATED_DEFAULTS:
            continue
        old_days, old_holiday, new_key = OUTDATED_DEFAULTS[key]
        if (cells[4], cells[5]) != (old_days, old_holiday) or new_key not in defaults:
            continue
        new = defaults[new_key]
        row_no = offset + 2
        if new_key == key:  # 同一功能：只改 F 日期、G 遇例假日，名稱／時間等其他欄位保留
            data.append({"range": f"'{SHEET_NAME}'!F{row_no}:G{row_no}", "values": [new[5:7]]})
        else:  # 換功能代號：整列換成新預設
            data.append({"range": f"'{SHEET_NAME}'!B{row_no}:I{row_no}", "values": [new[1:9]]})
            rows[offset] = [new_key]
        log(f"「{SHEET_NAME}」第 {row_no} 列 {key} 改成新預設：{new_key} {new[4]} {new[5]} 遇例假日{new[6]}")
    if data:
        service.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id, body={"valueInputOption": "RAW", "data": data}).execute()


def ensure_sheet(service=None, spreadsheet_id: str = "", log: Callable[[str], None] = print) -> bool:
    """沒有「排程設定」分頁就建立並寫入預設值；回傳是否新建。已存在時補上 Sheet 缺少的功能列（不改既有列）。"""
    if service is None:
        service, spreadsheet_id = _service_and_id()
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id, fields="sheets.properties.title").execute()
    titles = {s["properties"]["title"] for s in meta.get("sheets", [])}
    if SHEET_NAME not in titles:
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": [{"addSheet": {"properties": {"title": SHEET_NAME,
                                                            "gridProperties": {"frozenRowCount": 1}}}}]},
        ).execute()
        service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id, range=f"'{SHEET_NAME}'!A1", valueInputOption="RAW",
            body={"values": [HEADER + [RECORD_HEADER]] + [with_record(r, len(HEADER)) for r in DEFAULT_ROWS]},
        ).execute()
        log(f"已建立「{SHEET_NAME}」分頁（{len(DEFAULT_ROWS)} 個功能）")
        return True
    rows = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id, range=f"'{SHEET_NAME}'!B2:G").execute().get("values", [])
    header_row = (service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id, range=f"'{SHEET_NAME}'!1:1").execute().get("values") or [[]])[0]
    record_index, _exists = record_col_index(header_row)
    _upgrade_outdated_rows(service, spreadsheet_id, rows, log)
    have = {str(r[0]).strip() for r in rows if r}
    missing = [row for row in DEFAULT_ROWS if row[1] not in have]
    if missing:
        service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id, range=f"'{SHEET_NAME}'!A:{col_letter(record_index)}", valueInputOption="RAW",
            insertDataOption="INSERT_ROWS", body={"values": [with_record(r, record_index) for r in missing]},
        ).execute()
        log(f"「{SHEET_NAME}」補上新功能：{'、'.join(r[1] for r in missing)}")
    _fill_system_column(service, spreadsheet_id, rows, log)
    _fill_record_column(service, spreadsheet_id, rows, header_row, log)
    return False


def _fill_system_column(service, spreadsheet_id: str, rows: list[list], log: Callable[[str], None]) -> None:
    """J 欄沒有標題就補「系統名稱」；既有列 J 欄空白、功能代號認得的就填上（不改有填的）。

    rows＝B2:G 的值（_upgrade_outdated_rows 處理過）；新補上的列 append 時已經帶 J。"""
    current = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id, range=f"'{SHEET_NAME}'!{SYSTEM_COL}1:{SYSTEM_COL}{len(rows) + 1}",
    ).execute().get("values", [])
    current += [[]] * (len(rows) + 1 - len(current))
    data = []
    if not (current[0] and str(current[0][0]).strip()):
        data.append({"range": f"'{SHEET_NAME}'!{SYSTEM_COL}1", "values": [[HEADER[9]]]})
    for offset, row in enumerate(rows):
        key = str(row[0]).strip() if row else ""
        cell = current[offset + 1]
        name = system_name(key)
        if name and not (cell and str(cell[0]).strip()):
            data.append({"range": f"'{SHEET_NAME}'!{SYSTEM_COL}{offset + 2}", "values": [[name]]})
    if data:
        service.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id, body={"valueInputOption": "RAW", "data": data}).execute()
        log(f"「{SHEET_NAME}」系統名稱欄補上 {len(data)} 格")


def _fill_record_column(service, spreadsheet_id: str, rows: list[list], header_row: list,
                        log: Callable[[str], None]) -> None:
    """依標題找「完成記行事曆」欄（沒有就加在最後一個有標題的欄位後面）；空白的格子填預設
    （D 欄有「每」＝高頻→FALSE，其他 TRUE），已勾選／取消的不改。rows＝B2:G 的值；新補上的列 append 時已經帶值。"""
    index, exists = record_col_index(header_row)
    col = col_letter(index)
    current = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id, range=f"'{SHEET_NAME}'!{col}1:{col}{len(rows) + 1}",
    ).execute().get("values", []) if exists else []
    current += [[]] * (len(rows) + 1 - len(current))
    data = []
    if not exists:
        data.append({"range": f"'{SHEET_NAME}'!{col}1", "values": [[RECORD_HEADER]]})
    for offset, row in enumerate(rows):
        key = str(row[0]).strip() if row else ""
        cell = current[offset + 1]
        if key and not (cell and str(cell[0]).strip()):
            time_text = row[2] if len(row) > 2 else ""
            data.append({"range": f"'{SHEET_NAME}'!{col}{offset + 2}",
                         "values": [[default_record_calendar(time_text)]]})
    if data:
        service.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id, body={"valueInputOption": "RAW", "data": data}).execute()
        log(f"「{SHEET_NAME}」完成記行事曆欄補上 {len(data)} 格")


def load_rules(log: Callable[[str], None] = print) -> tuple[list[Rule], bool]:
    """回傳 (規則, 是否從 Sheet 讀到)。讀不到時用預設值。"""
    try:
        service, spreadsheet_id = _service_and_id()
        ensure_sheet(service, spreadsheet_id, log=log)
        values = service.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id, range=f"'{SHEET_NAME}'!A1:ZZ",
            valueRenderOption="UNFORMATTED_VALUE").execute().get("values", [])
    except Exception as exc:
        log(f"::warning::讀不到「{SHEET_NAME}」，改用程式內建的預設排程：{exc}")
        return default_rules(), False
    index, exists = record_col_index(values[0] if values else [])
    rules = [r for r in (parse_row(row[:len(HEADER)], row[index] if exists and index < len(row) else None)
                         for row in values[1:]) if r]
    for r in rules:
        for err in r.errors:
            log(f"::warning::「{SHEET_NAME}」{r.key}：{err}（這列不會執行）")
    return rules, True


def get_rule(key: str, log: Callable[[str], None] = lambda _t: None) -> Optional[Rule]:
    """執行中的功能查自己在「排程設定」的那一列（時間／頻率／日期／遇例假日）。讀不到 Sheet 時用預設值。"""
    rules, _ok = load_rules(log=log)
    return next((r for r in rules if r.key == key), None)


def last_target_date(rule: Rule, day: date, is_workday: Callable[[date], bool]) -> Optional[date]:
    """day 那個月「日期」欄的最後一天，遇例假日提前時改成實際執行的那個工作日（例：10 日週日 → 8 日）。"""
    days = month_days(rule.days, day)
    if not days:
        return None
    last = day.replace(day=days[-1])
    return previous_workday(last, is_workday) if rule.holiday == HOLIDAY_EARLIER else last


def get_mode(key: str, default: str = MODE_DIRECT, log: Callable[[str], None] = print) -> str:
    """執行中的功能查自己的執行方式（盤點後自動排入／盤點後等確認）。讀不到用預設。"""
    import os

    override = os.getenv("SCHEDULE_MODE", "").strip()
    if override in MODES:
        return override
    rules, _ok = load_rules(log=lambda _t: None)
    for r in rules:
        if r.key == key and r.mode in MODES:
            return r.mode
    return default
