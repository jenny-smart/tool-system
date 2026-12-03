# ============================================================
# 檔名：ordersapp.py
# 版本：v8.98
# 模組：服務訂單系統主畫面／統一功能選單
# 最後更新：2026-12-02
#
# v8.98
# - 新增功能「未配班提醒」（function/unassigned_alert_page.py），放在 B 類「未配班檢查」下方：
#   每 30 分鐘檢查設定的日期區間（可多個），同一時段未配班 ≥ 2 人（可改）就跳視窗；開啟後每頁都會檢查。
# v8.97
# - 新增獨立功能「近日期訂單檢查」（function/close_date_check_page.py），放在 D 類「金額期間檢查」下方：
#   今天以後同電話的訂單服務日期相差 ≤ 門檻天數（預設 6）、且至少一筆非代客預訂 → 列出，抓重複下單。
#
# v8.96
# - 修正 v8.95 清模組重載時，多個分頁同時匯入 orders／shared.text_parsing 造成 _DeadlockError：
#   載入改用程序共用的鎖，一次只讓一個分頁載入，失敗清掉重試 3 次。
#
# v8.95
# - 熱重載後 service_pricing 仍是舊版（缺 price_status）時，連同 orders／shared／function 一起清掉重新匯入。
#
# v8.94
# - 新增獨立功能「金額期間檢查」（function/price_period_check_page.py），放在 D 類「代客預訂LINE比對」下方：
#   掃訂購日期／服務日期區間的訂單，找出改期跨大掃除期間（或平日↔假日）後金額沒重算、需重新成立的訂單。
#
# v8.93
# - 「整理預約下次服務」改名「評價管理預約下次服務」；搜尋結果可寫入內勤工作表單「評價預約」，
#   姓名帶 LINE 連結、電話帶查詢連結、地址取自該次評價訂單（與每日排程共用 rating_schedule.append_bookings）。
#
# v8.92
# - 「整理姓名／電話連結」新增地址欄：姓名或電話空白時用地址查後台訂單管理，回填姓名／電話並加連結。
# v8.91
# - 「VIP 訂單／Google 日曆同步」從 B 類移到 D 類（稽核比對工具），放在「後台／Google 日曆雙向比對」下方。
# v8.90
# - 「評價預約成單」從 F 類移到 A 類（建單／成單流程），放在「批次建單優化＋雲端批次成單」下方。
# v8.89
# - orders.py 載入失敗（GitHub 更新後熱重載留下殘缺模組，KeyError: 'shared'）時，
#   先清掉 orders／quick_order／shared.*／function.* 再匯入一次；仍失敗才顯示錯誤並提示 Reboot app。
# v8.88
# - 新增獨立功能「未配班檢查」（function/unassigned_staff_page.py），放在 B 類「檸檬人統計」下方：
#   ① 成立保留單：日期區間內有未配班就成立檸檬保留單，同一天同一時段合成一張（人數＝人數、時數取最短）。
#   ② 記錄未配班人員：未來 2 週只剩 1 位未配班的時段，記到獨立行事曆（SCHEDULE_NOTICE_CALENDAR_ID）。
# v8.87
# - 新增獨立功能「檸檬人統計」（memo_system.ui 的 📊 檸檬人統計），放在 B 類「檸檬人換正式專員」
#   下方：依月份或日期區間統計每日上午／下午／全天訂單裡的檸檬人（不含檸檬保留單、未配班），
#   產生「檸檬人待換專員進度」文字。
# v8.86
# - 新增獨立功能「代客預訂LINE比對」（function/line_compare_page.py），放在 D. 稽核比對工具
#   「查詢無LINE連結訂單」下方：撈出訂購日期區間內已付款／待付款的代客預訂訂單，
#   貼到內勤工作表單「line比對」分頁（訂購人帶 LINE 連結、電話帶訂單管理搜尋連結）。
# v8.85
# - 新增獨立功能「評價預約成單」（function/rating_booking_order_page.py），放在 F 類
#   「整理預約下次服務」下方：「評價預約」分頁指定列先預覽，再交給雲端成單
#   （.github/workflows/rating-booking-order.yml），A 欄寫訂單編號、L 欄寫結果。
# v8.84
# - 新增獨立功能「評價管理客訴」（function/rating_complaint_page.py），放在 F 類
#   「整理預約下次服務」上方：尚可／不滿意／滿意但有負面意見的評價 → 清潔客訴。
# - 新增獨立功能「整理姓名／電話連結」（function/sheet_link_tool.py），放在
#   F. 會員／客戶管理「整理預約下次服務」下方：任一工作表的姓名加 LINE 連結、
#   電話加訂單管理電話查詢連結（可指定 Sheet ID、工作表名稱、姓名／電話欄）。
# - 「檸檬保留刪除地址」從 A 移到 F. 會員／客戶管理（會員喜好設定下方）：刪的是會員地址，不是建單流程。
# v8.83
# - 功能選單新增「C. 客服備註」：訂單客服備註、客人備註查詢（上下相鄰）、儲值獎金備註；
#   原 C～F 依序改為 D～G。訂單客服備註、客人備註查詢說明改成目前功能。
# - 檸檬保留單取消、檸檬保留刪除地址移到 A（接在檸檬保留單建單後）；
#   B 最後兩項改為 評估文字工具、排班管理。
# - 「已成單預約完成通知」顯示名稱改為「批次成單預約完成通知」並改寫說明（內部 mode 不變）。
# v8.82
# - 新增獨立功能「客人備註查詢」（function/customer_memo_query.py），放在
#   C. 稽核比對工具，不併在訂單客服備註內。
# v8.81（同步 orders-system #103～#141）
# - 新增「檸檬保留刪除地址」「颱風假訂單移轉」。
# - 三種批次成單共用「本次預約對象」（預約條件階段）、O 欄內容篩選、dev 測試副本；
#   雲端批次可暫停／立即停止。
# - 取消訂單手機可留空；新客／舊客多筆、優惠代碼、紙本／捐贈發票；保留單分輪建立可暫停。
# v8.80
# - 新增「批次建單優化＋雲端批次成單」（function/cloud_batch_booking.py；
#   GitHub Actions 執行 python -m shared.cloud_batch_booking）。
# - 原「批次建單」固定走單筆 runner；「批次建單優化」改走混合分組 runner，
#   兩者共用斷點保護與中斷復原（shared/hybrid_batch_runner.py）。
# v8.79
# - 功能選單分類標題改依功能名稱放置（比照 orders-system），修正「取消訂單」
#   被歸到 A 類的問題。
# - 修正 Streamlit 更新後仍快取舊版 orders.py 時，功能頁直接匯入新函式而啟動失敗：
#   缺少必要函式時自動重載 orders.py；若部署檔案確實不完整，顯示缺少的函式名稱。
# v8.78
# - 新增「檸檬人換正式專員」通用入口，適用所有含檸檬人占位的訂單。
# - 功能選單增加 mode 唯一化保護，避免同一功能因後續合併意外重複顯示。
# - 保留「批次建單優化」「檸檬保留單建單／取消」各一個正式入口。
# v8.77
# - 新增「批次建單優化」：日期區間 × 複數時段批次查班及建單，不影響舊批次建單。
# - 新增「檸檬保留單建單」「檸檬保留單取消」正式選單入口。
# - memo 功能直接改走 function/memo_router.py（內部統一使用 memo_system/，與 orders-system 相同）。
# - VIP Calendar patch 改由單一 patch bundle 套用。
# ============================================================
# -*- coding: utf-8 -*-
__version__ = "8.81"

import importlib

import streamlit as st
from datetime import date, timedelta

def _purge_stale_modules():
    """GitHub 更新後 Streamlit 熱重載可能留下殘缺的 shared／function 套件（KeyError: 'shared'），清掉再匯入一次。"""
    import sys

    for _name in list(sys.modules):
        if _name in ("orders", "quick_order", "service_pricing", "shared", "function") or _name.startswith(("shared.", "function.")):
            sys.modules.pop(_name, None)


# 同一個 Streamlit 程序裡多個分頁會同時重跑本檔。清模組後若兩個分頁一起重新匯入
# orders ⇄ shared.text_parsing（互相 import），會出現 _DeadlockError，所以整段載入用
# 程序共用的鎖（放在 sys 上，熱重載也不會換掉），一次只讓一個分頁載入；失敗清掉重試。
import sys as _sys
import threading as _threading
import time as _time

_IMPORT_LOCK = _sys.__dict__.setdefault("_ordersapp_import_lock", _threading.RLock())
_PAGE_MODULES = ('function.ui_common', 'function.consistency_check', 'function.calendar_check', 'function.cleaner_next_day_reminder', 'function.weekend_reminder_page', 'function.no_line_link_search', 'function.line_compare_page', 'function.price_period_check_page', 'function.close_date_check_page', 'function.customer_memo_query', 'function.bonus_note', 'function.cleaning_pattern_ui', 'function.main_sub_order_ui', 'function.order_creation', 'function.line_notice_generator', 'function.completed_booking_notice', 'function.next_appointment_list', 'function.rating_complaint_page', 'function.rating_booking_order_page', 'function.sheet_link_tool', 'function.next_service_time_updater', 'function.member_preferences', 'function.member_phone_lookup', 'function.batch_booking_optimized', 'function.cloud_batch_booking', 'function.reserve_menu', 'function.lemon_staff_replacement', 'function.unassigned_staff_page', 'function.unassigned_alert_page')


def _load_modules():
    with _IMPORT_LOCK:
        # GitHub 更新後熱重載不一定會重新載入 service_pricing（曾出現
        # module 'service_pricing' has no attribute 'price_status'）；缺新函式就整批清掉重載。
        import service_pricing as _service_pricing
        if not all(hasattr(_service_pricing, _n) for _n in ("price_status", "period_price_mismatch")):
            _purge_stale_modules()
        last_error = None
        for _attempt in range(3):
            try:
                core = importlib.import_module("orders")
                for _name in _PAGE_MODULES:
                    importlib.import_module(_name)
                return core
            except Exception as exc:
                last_error = exc
                _purge_stale_modules()
                _time.sleep(0.5)
        raise last_error


try:
    orders_core = _load_modules()
except Exception as e:
    st.error(f"orders.py 載入失敗：{type(e).__name__}: {e}（請到 Streamlit Cloud 按 Reboot app）")
    st.stop()

# 功能頁（function/*.py）在匯入時以 from orders import ... 取用的函式。
_REQUIRED_ORDERS_NAMES = [
    "run_process_web",
    "get_region_by_address",
    "run_standalone_consistency_check",
    "run_backend_calendar_consistency_check",
    "format_calendar_consistency_issue",
    "get_calendar_compare_allowed_region",
    "find_orders_without_line_link",
    "find_pending_stored_value_orders",
    "add_bonus_note_to_order",
    "apply_bonus_notes",
    "load_worksheet",
    "fetch_member_edit_page",
    "submit_member_preferences",
    "fetch_recent_service_records",
]

# Streamlit 可能在 GitHub 更新後沿用記憶體中的舊版 orders 模組。只有在偵測到
# 函式不完整時才重載一次，避免功能頁因直接 from-import 新函式而啟動失敗。
_missing_orders_names = [
    name for name in _REQUIRED_ORDERS_NAMES if not hasattr(orders_core, name)
]
if _missing_orders_names:
    try:
        orders_core = importlib.reload(orders_core)
    except Exception as e:
        st.error(f"orders.py 重新載入失敗：{type(e).__name__}: {e}")
        st.stop()
    _missing_orders_names = [
        name for name in _REQUIRED_ORDERS_NAMES if not hasattr(orders_core, name)
    ]

if _missing_orders_names:
    st.error(
        "orders.py 目前版本不完整，請確認 Streamlit 已部署 GitHub main 最新版本。"
        + "\n缺少："
        + "、".join(_missing_orders_names)
    )
    st.stop()

from env import GOOGLE_CALENDAR_MAP
from accounts import ACCOUNTS
from function.ui_common import step, info_panel
from function import consistency_check as _consistency_check_page
from function import calendar_check as _calendar_check_page
from function import cleaner_next_day_reminder as _cleaner_next_day_page
from function import weekend_reminder_page as _weekend_reminder_page
from function import no_line_link_search as _no_line_link_page
from function import line_compare_page as _line_compare_page
from function import price_period_check_page as _price_period_check_page
from function import close_date_check_page as _close_date_check_page
from function import customer_memo_query as _customer_memo_page
from function import bonus_note as _bonus_note_page
from function import order_creation as _order_creation_page
from function import line_notice_generator as _line_notice_page
from function import completed_booking_notice as _completed_notice_page
from function import next_appointment_list as _next_appointment_page
from function import rating_complaint_page as _rating_complaint_page
from function import rating_booking_order_page as _rating_booking_order_page
from function import sheet_link_tool as _sheet_link_page
from function import next_service_time_updater as _next_service_time_page
from function import member_preferences as _member_preferences_page
from function import member_phone_lookup as _member_phone_lookup_page
from function import batch_booking_optimized as _batch_booking_optimized_page
from function import cloud_batch_booking as _cloud_batch_booking_page
from function import reserve_menu as _reserve_menu_page
from function import lemon_staff_replacement as _lemon_staff_replacement_page
from function import unassigned_staff_page as _unassigned_staff_page
from function import unassigned_alert_page as _unassigned_alert_page
from function.memo_router import render as _render_memo

try:
    import quick_order
except Exception as e:
    st.error(f"quick_order.py 載入失敗：{type(e).__name__}: {e}")
    st.stop()

st.set_page_config(page_title="服務訂單系統", page_icon="🧹", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=Space+Grotesk:wght@500;700&display=swap');
:root {
    --lemon: #F5C518; --lemon-dark: #D4A017; --lemon-soft: #FFFBEA;
    --lemon-mid: #FFF3C4; --charcoal: #1C1C1E; --ink: #3A3A3C;
    --muted: #8E8E93; --border: #E5E5EA; --surface: #FFFFFF;
    --success: #34C759; --danger: #FF3B30; --radius: 14px;
}
html, body, [class*="css"] { font-family: 'Noto Sans TC', sans-serif; color: var(--charcoal); }
#MainMenu, footer, header { visibility: hidden; }
[data-testid="stAppViewContainer"] { background: #FAFAFA; }
.block-container { padding-top: 2rem !important; padding-bottom: 2rem !important; max-width: 1180px !important; }
.hero { background: linear-gradient(135deg, #FFFDF0 0%, #FFFBEA 100%); border: 1.5px solid var(--lemon-mid); border-radius: var(--radius); padding: 2rem 2.5rem 1.6rem; margin-bottom: 2rem; display: flex; align-items: center; gap: 1.2rem; box-shadow: 0 2px 12px rgba(245,197,24,0.10); }
.hero-emoji { font-size: 3rem; line-height: 1; }
.hero-title { font-family: 'Space Grotesk', sans-serif; font-size: 1.9rem; font-weight: 700; color: var(--charcoal); letter-spacing: -0.5px; }
.hero-sub { color: var(--ink); font-size: 0.92rem; margin-top: 0.3rem; opacity: 0.78; }
.step-pill { display: inline-flex; align-items: center; gap: 0.5rem; background: var(--lemon-mid); border: 1.5px solid var(--lemon); border-radius: 30px; padding: 0.28rem 0.9rem; font-size: 0.78rem; font-weight: 700; color: var(--charcoal); margin-bottom: 0.9rem; letter-spacing: 0.02em; }
.step-num { background: var(--lemon); border-radius: 50%; width: 20px; height: 20px; display: inline-flex; align-items: center; justify-content: center; font-size: 0.72rem; font-weight: 700; }
.sec-label { font-size: 12px; font-weight: 700; color: var(--muted); letter-spacing: .04em; margin-bottom: 8px; }
.hint-box { background: var(--lemon-soft); border-left: 4px solid var(--lemon); border-radius: 0 8px 8px 0; padding: 0.75rem 1rem; font-size: 0.9rem; color: var(--ink); margin-top: 0.6rem; }
[data-testid="stTextInput"] label, [data-testid="stNumberInput"] label, [data-testid="stSelectbox"] label, [data-testid="stMultiSelect"] label, [data-testid="stDateInput"] label, [data-testid="stRadio"] label { font-size: 13px !important; color: var(--ink) !important; font-weight: 700 !important; }
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input, [data-testid="stSelectbox"] > div > div, [data-testid="stMultiSelect"] > div > div, [data-testid="stDateInput"] input { border-radius: 10px !important; border: 1.5px solid var(--border) !important; background: white !important; font-size: 15px !important; }
[data-testid="stButton"] > button { background: var(--lemon) !important; color: var(--charcoal) !important; border: none !important; border-radius: 10px !important; font-size: 15px !important; font-weight: 700 !important; padding: 0.55rem 1.2rem !important; box-shadow: 0 2px 10px rgba(245,197,24,0.28) !important; }
[data-testid="stButton"] > button:hover { background: var(--lemon-dark) !important; transform: translateY(-1px) !important; }
[data-testid="stButton"] > button:disabled { background: #D1D5DB !important; color: #777 !important; }
[data-testid="stAlert"] { border-radius: 10px !important; font-size: 14px !important; }
hr { border-color: #e8e8e8 !important; margin: 1.4rem 0 !important; }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero">
  <div class="hero-emoji">🧹</div>
  <div>
    <div class="hero-title">服務訂單系統</div>
    <div class="hero-sub">支援批次建單、保留單、舊客／新客建單、LINE 通知、確認信與 Google 日曆同步。</div>
  </div>
</div>
""", unsafe_allow_html=True)

step("1", "登入與環境設定")
col_e, col_p, col_env = st.columns([3.2, 3.2, 1.2])
with col_e:
    backend_email = st.text_input("後台帳號")
with col_p:
    backend_password = st.text_input("後台密碼", type="password")
with col_env:
    env_label = st.selectbox("環境", ["prod（正式機 backend）", "dev（測試機 backend-dev）"], index=0)
    env = "dev" if env_label.startswith("dev") else "prod"

# 未配班提醒（開啟時每頁都會檢查；設定在功能選單「未配班提醒」）
_unassigned_alert_page.render_watcher(backend_email, backend_password, env)

st.markdown("<hr>", unsafe_allow_html=True)

# 服務金額設定（比照 orders-system：登入區下方、功能選單上方）
from service_pricing import render_settings as _render_service_pricing_settings
_render_service_pricing_settings(st)

step("2", "功能選單")

FUNCTION_OPTIONS = [
    # ---------- A. 建單／成單流程 ----------
    ("批次建單：從 Google Sheet 逐列建立訂單、寄確認信、同步日曆。", "orders", "批次建單（Google Sheet）"),
    ("批次建單優化：儲值金訂單依同一人＋同一地址分組，可一次複選多個日期／時段建單。", "orders", "批次建單優化"),
    ("批次建單優化＋雲端批次成單：沿用批次優化核心，由雲端背景持續成單至完成。", "orders", "批次建單優化＋雲端批次成單"),
    ("評價預約成單：內勤工作表單「評價預約」指定列，依表上日期（各約一單／擇一）交給雲端成單，寫回訂單編號與結果。", "orders", "評價預約成單"),
    ("檸檬保留單建單：依日期區間、時段與保留率分析班表並批次成立保留單。", "orders", "檸檬保留單建單"),
    ("檸檬保留單取消：依期間、複選時段與客人備註安全篩選並批次取消保留單。", "orders", "檸檬保留單取消"),
    ("建立舊客訂單：電話查會員、帶入歷史資料建單；需求搜尋整合在此流程內。", "orders", "建立舊客訂單"),
    ("建立新客訂單：貼上制式文字拆成欄位，供客服修改後建立訂單。", "orders", "建立新客訂單"),
    ("主單＋補單：大單一次刷卡，主單收款（可放檸檬人）、補單補實際人數時段並折到 0，寫合併備註。", "orders", "主單＋補單"),
    ("建立儲值金訂單：客人自行儲值／購買金額建單，付款方式與發票自動沿用會員最近一次設定。", "orders", "建立儲值金訂單"),
    ("訂單轉換：原單轉多筆新單，各建折價券，混合配班。", "orders", "訂單轉換"),
    ("儲值金補價差：兩段式流程，先建儲值金清零單，再建客付補差價單。", "orders", "儲值金補價差"),
    # ---------- B. 訂單附屬功能 ----------
    ("取消訂單：依電話（可留空）、服務月份／日期區間與付款狀態搜尋訂單，處理退款與備註。", "orders", "取消訂單"),
    ("檸檬人換正式專員：搜尋含檸檬人占位的訂單，依交通與配班規範推薦正式專員。", "orders", "檸檬人換正式專員"),
    ("檸檬人統計：依月份或日期區間，統計每日上午／下午／全天訂單裡待換專員的檸檬人數（不含檸檬保留單），產生進度文字。", "memo", "檸檬人統計"),
    ("未配班檢查：① 有未配班就成立檸檬保留單（同時段合成一張、時數取最短）；② 未來 2 週只剩 1 位未配班的時段記到獨立行事曆。", "orders", "未配班檢查"),
    ("未配班提醒：每 30 分鐘檢查設定的日期區間（可多個），同一時段未配班 ≥ 2 人（可改）就跳視窗提醒。", "orders", "未配班提醒"),
    ("颱風假訂單移轉／比對：颱風假（可連放多天）訂單依時段逐筆用「修改日期」移到指定日期區間，時段不變；並可比對移轉後訂單目前日期，找出又被改過的訂單。", "orders", "颱風假訂單移轉"),
    ("訂單班表記錄與返回：先記錄執行日期區間的訂單班表（日期／時段／專員），人員或日期被調整後可返回記錄的班表，執行前後都可複製名單。", "orders", "訂單班表記錄與返回"),
    ("評估文字工具：貼入評估內容，自動產生含時數／移除時數兩種版本文字。", "memo", "評估文字工具"),
    ("排班管理：排班匯入、檸檬人空檔查詢、清空排班。", "memo", "排班管理"),
    # ---------- C. 客服備註 ----------
    ("訂單客服備註：比對同地址前次服務，複製客服備註、標記服務異動（項目／時間／VIP 非儲值金／N→O），列表勾選批次或單筆寫入。", "memo", "訂單客服備註"),
    ("客人備註查詢：依購買日期區間列出客人備註非空白、客服備註需註記的訂單（每日 10:30 排程貼內勤工作表單）。", "orders", "客人備註查詢"),
    ("儲值獎金備註：搜尋儲值金訂單，依姓名把獎金專員名字加進客服備註。", "orders", "儲值獎金備註"),
    # ---------- D. 稽核比對工具 ----------
    ("雙向訂單檢查：Google Sheet vs. 後台，針對已有訂單編號的工作表跟後台做雙向比對。", "orders", "雙向訂單檢查"),
    ("後台／Google 日曆雙向比對：後台 vs. Google 日曆，以事件時間與顏色做雙向比對。", "orders", "後台／Google 日曆雙向比對"),
    ("VIP 訂單／Google 日曆同步：同時查詢後台訂單與 Google 日曆，支援異動、取消、暫停與日曆更新。", "orders", "VIP 訂單／Google 日曆同步"),
    ("查詢無LINE連結訂單：搜尋訂購資訊裡沒有LINE連結的訂單。", "orders", "查詢無LINE連結訂單"),
    ("代客預訂LINE比對：撈出訂購日期區間內已付款／待付款的代客預訂訂單，貼到內勤工作表單「line比對」分頁，供比對 LINE 對話。", "orders", "代客預訂LINE比對"),
    ("金額期間檢查：掃訂購日期／服務日期區間的訂單，找出改期跨大掃除期間（或平日↔假日）後金額沒重算、需重新成立的訂單。", "orders", "金額期間檢查"),
    ("近日期訂單檢查：今天以後同一位客人服務日期很接近、且至少一筆是客人自己下的（非代客預訂）訂單，抓重複下單。", "orders", "近日期訂單檢查"),
    # ---------- E. LINE 通知／提醒 ----------
    ("批次成單預約完成通知：批次建單後，依排程工作表把同一客人的多筆訂單合成一則 LINE 預約完成通知（先核對日曆與後台），並寫回工作表。", "orders", "已成單預約完成通知"),
    ("LINE 通知產生器：輸入訂單編號（含儲值金購買單）補產生通知訊息，支援多筆同時產生；可選擇標記日曆有無行程。", "orders", "LINE 通知產生器"),
    ("週末服務 LINE 提醒：篩選週末已付款訂單、產生提醒訊息並追蹤回覆。", "orders", "週末服務 LINE 提醒"),
    ("專員隔日上班提醒：依服務日期彙整每位專員班次與 LINE 聊天連結。", "orders", "專員隔日上班提醒"),
    # ---------- F. 會員／客戶管理 ----------
    ("會員手機查詢：貼上姓名／LINE 或讀取 Google Sheet 指定列，查詢手機並核對會員。", "orders", "會員手機查詢"),
    ("會員喜好設定：輸入電話查會員，設定喜愛專員性別與喜愛／不喜愛專員。", "orders", "會員喜好設定"),
    ("檸檬保留刪除地址：只留信義路、館前路兩個地址，其他不再使用的客人地址一次刪除。", "orders", "檸檬保留刪除地址"),
    ("評價管理客訴：評價為尚可／不滿意，或滿意但意見有負面內容，登記到內勤工作表單「清潔客訴」。", "orders", "評價管理客訴"),
    ("評價管理預約下次服務：搜尋評價日期區間內有填預約下次服務的評價，整理名單並可寫入「評價預約」（姓名／電話帶連結、地址取自該次評價訂單）。", "orders", "評價管理預約下次服務"),
    ("整理姓名／電話連結：任一工作表指定姓名／電話欄，姓名加 LINE 連結、電話加訂單管理電話查詢連結；姓名或電話空白時可用地址查後台回填。", "orders", "整理姓名／電話連結"),
    ("更新建議下次服務時間：依地址＋電話查後台最近3次服務日期並寫回 Sheet。", "orders", "更新建議下次服務時間"),
    # ---------- G. 財務功能 ----------
    ("台北/台中區對帳：ATM 待付款清單查詢、配對銀行明細、更新系統對帳。", "memo", "台北/台中區對帳"),
    ("桃園/新竹/高雄區對帳：依付款日期、付款狀態搜尋 ATM 訂單並比對銀行明細。", "memo", "桃園/新竹/高雄區對帳"),
    ("服務異動：車馬費／異動費、服務前後加減時、退款與客訴退款等分階段處理。", "memo", "服務異動"),
]

# 防呆：同一 mode 最多只保留一個選單項目，避免合併分支後重複顯示。
_unique_options = []
_seen_modes = set()
for _option in FUNCTION_OPTIONS:
    if _option[2] in _seen_modes:
        continue
    _seen_modes.add(_option[2])
    _unique_options.append(_option)
FUNCTION_OPTIONS = _unique_options

_MEMO_SECTION_MAP = {
    "訂單客服備註": "📋 客服作業",
    "排班管理": "📅 排班管理",
    "檸檬人統計": "📊 檸檬人統計",
    "評估文字工具": "📐 評估文字工具",
    "台北/台中區對帳": "💰 財務對帳",
    "桃園/新竹/高雄區對帳": "💳 付款後5碼及星和診所比對",
    "服務異動": "🔄 服務異動",
}

# 分類標題依功能名稱放置（比照 orders-system），避免增刪選單項目後
# 依索引放置的標題錯位（例如「取消訂單」被歸到 A 類）。
_CATEGORY_HEADERS_BY_FEATURE = {
    "批次建單（Google Sheet）": "A. 建單／成單流程",
    "取消訂單": "B. 訂單附屬功能",
    "訂單客服備註": "C. 客服備註",
    "雙向訂單檢查": "D. 稽核比對工具",
    "已成單預約完成通知": "E. LINE 通知／提醒",
    "會員手機查詢": "F. 會員／客戶管理",
    "台北/台中區對帳": "G. 財務功能",
}
_menu_display_options = []
_menu_option_targets = []
_menu_counter = 0
for _opt_idx, _opt in enumerate(FUNCTION_OPTIONS):
    if _opt[2] in _CATEGORY_HEADERS_BY_FEATURE:
        _menu_display_options.append(f"── {_CATEGORY_HEADERS_BY_FEATURE[_opt[2]]} ──")
        _menu_option_targets.append(None)
    _menu_counter += 1
    _menu_display_options.append(f"{_menu_counter}. {_opt[0]}")
    _menu_option_targets.append(_opt_idx)

_menu_default_index = next(i for i, t in enumerate(_menu_option_targets) if t is not None)
selected_label = st.selectbox("功能選單", _menu_display_options, index=_menu_default_index, key="unified_function_select")
_selected_pos = _menu_display_options.index(selected_label)
_selected_target = _menu_option_targets[_selected_pos]
if _selected_target is None:
    st.info("這是分類標題，請改選下面的功能項目。")
    st.stop()
_selected_option = FUNCTION_OPTIONS[_selected_target]
_system_key, mode = _selected_option[1], _selected_option[2]

# 網頁上按下的每個功能都記一筆到主控表「order-system執行Log-年度」（執行／成功／失敗）
from shared import unified_log as _unified_log

_unified_log.install_streamlit_hooks(st, _selected_option[0], str(st.session_state.get("username", "") or ""))

st.markdown("<hr>", unsafe_allow_html=True)

if _system_key == "memo":
    _render_memo(_MEMO_SECTION_MAP.get(mode, mode), backend_email, backend_password, env)
    st.stop()

if mode == "批次建單優化":
    _batch_booking_optimized_page.render(backend_email, backend_password, env)
    st.stop()

if mode == "批次建單優化＋雲端批次成單":
    _cloud_batch_booking_page.render(env)
    st.stop()

if mode == "檸檬保留單建單":
    _reserve_menu_page.render_create(backend_email, backend_password, env)
    st.stop()

if mode == "檸檬保留單取消":
    _reserve_menu_page.render_cancel(backend_email, backend_password, env)
    st.stop()

if mode == "檸檬保留刪除地址":
    _reserve_menu_page.render_address_cleanup(backend_email, backend_password, env)
    st.stop()

if mode == "颱風假訂單移轉":
    from function import typhoon_transfer_page as _typhoon_transfer_page
    from function.ui_common import copy_button as _copy_button

    step("3", "颱風假訂單移轉")
    _typhoon_transfer_page.render(backend_email, backend_password, env, copy_button=_copy_button)
    st.stop()

if mode == "訂單班表記錄與返回":
    from function import reschedule_page as _reschedule_page
    from function.ui_common import copy_button as _copy_button

    step("3", "訂單班表記錄與返回")
    _reschedule_page.render(backend_email, backend_password, env, copy_button=_copy_button)
    st.stop()

if mode == "未配班檢查":
    _unassigned_staff_page.render(backend_email, backend_password, env)
    st.stop()

if mode == "未配班提醒":
    _unassigned_alert_page.render(backend_email, backend_password, env)
    st.stop()

if mode == "檸檬人換正式專員":
    _lemon_staff_replacement_page.render(backend_email, backend_password, env)
    st.stop()

if mode == "取消訂單":
    from function.cancel_order import render_cancel_order
    step("3", "取消訂單")
    info_panel("功能說明", [
        "依手機號碼搜尋一般訂單，不限定 VIP；手機號碼可留空，改查日期區間內全部客人（可再用姓名篩選）。",
        "服務日期可用月份或日期區間查詢。",
        "付款狀態可選已付款或待付款。",
        "搜尋後可勾選一筆或多筆訂單處理取消、退款與備註。",
    ])
    render_cancel_order(backend_email.strip(), backend_password.strip(), env)
    st.stop()

if mode == "VIP 訂單／Google 日曆同步":
    import calendar as _calendar
    import function.vip_calendar_sync as _vcs
    from function.vip_calendar_patch_bundle import apply_all as _apply_vip_patches

    if not getattr(_vcs, "_ordersapp_vip_patches_applied", False):
        _apply_vip_patches(_vcs)
        _vcs._ordersapp_vip_patches_applied = True

    step("3", "VIP 訂單／Google 日曆同步")
    info_panel("功能說明", [
        "依 VIP 客戶手機號碼及月份／日期區間，同時查詢後台訂單與 Google 日曆。",
        "支援異動日期／時段、取消／暫停、新增或修改日曆事件。",
        "異動或新增訂單時會先確認後台該日期／時段可用。",
        "Google 日曆顏色：紫色＝未安排、黃色＝已安排、綠色＝暫停。",
    ])
    _query_mode = st.radio("查詢方式", ["月份", "日期區間"], horizontal=True, key="vipcal_query_mode")
    _today = date.today()
    if _query_mode == "月份":
        _year_options = list(range(_today.year - 1, _today.year + 3))
        _q1, _q2 = st.columns(2)
        with _q1:
            _query_year = st.selectbox("年份", _year_options, index=_year_options.index(_today.year), key="vipcal_query_year")
        with _q2:
            _query_month = st.selectbox("月份", list(range(1, 13)), index=_today.month - 1, format_func=lambda m: f"{m} 月", key="vipcal_query_month")
        _last_day = _calendar.monthrange(int(_query_year), int(_query_month))[1]
        _query_date_s = date(int(_query_year), int(_query_month), 1)
        _query_date_e = date(int(_query_year), int(_query_month), _last_day)
    else:
        _r1, _r2 = st.columns(2)
        with _r1:
            _query_date_s = st.date_input("查詢起日", value=_today - timedelta(days=30), key="vipcal_range_s")
        with _r2:
            _query_date_e = st.date_input("查詢迄日", value=_today + timedelta(days=90), key="vipcal_range_e")
        if _query_date_s > _query_date_e:
            st.error("查詢起日不可晚於查詢迄日")
            st.stop()
    st.session_state["vipcal_query_date_s"] = _query_date_s.isoformat()
    st.session_state["vipcal_query_date_e"] = _query_date_e.isoformat()
    st.caption(f"查詢範圍：{_query_date_s.isoformat()} ～ {_query_date_e.isoformat()}")
    _vcs.render_vip_calendar_sync(backend_email.strip(), backend_password.strip(), env)
    st.stop()

if mode == "批次建單（Google Sheet）":
    _order_creation_page.render_batch(backend_email, backend_password, env)
elif mode == "建立舊客訂單":
    _order_creation_page.render_old_customer(backend_email, backend_password, env)
elif mode == "建立新客訂單":
    _order_creation_page.render_new_customer(backend_email, backend_password, env)
elif mode == "主單＋補單":
    from function import main_sub_order_ui as _msui_page
    _msui_page.render_main_sub_page(backend_email, backend_password, env)
elif mode == "建立儲值金訂單":
    _order_creation_page.render_stored_value_order(backend_email, backend_password, env)
elif mode == "訂單轉換":
    _order_creation_page.render_order_conversion(backend_email, backend_password, env)
elif mode == "儲值金補價差":
    _order_creation_page.render_topup_diff(backend_email, backend_password, env)
elif mode == "雙向訂單檢查":
    _consistency_check_page.render(backend_email, backend_password, env, ACCOUNTS)
elif mode == "後台／Google 日曆雙向比對":
    _calendar_check_page.render(backend_email, backend_password, env, GOOGLE_CALENDAR_MAP)
elif mode == "專員隔日上班提醒":
    _cleaner_next_day_page.render(backend_email, backend_password, env)
elif mode == "週末服務 LINE 提醒":
    _weekend_reminder_page.render(backend_email, backend_password, env)
elif mode == "查詢無LINE連結訂單":
    _no_line_link_page.render(backend_email, backend_password, env)
elif mode == "代客預訂LINE比對":
    _line_compare_page.render(backend_email, backend_password, env)
elif mode == "金額期間檢查":
    _price_period_check_page.render(backend_email, backend_password, env)
elif mode == "近日期訂單檢查":
    _close_date_check_page.render(backend_email, backend_password, env)
elif mode == "客人備註查詢":
    _customer_memo_page.render(backend_email, backend_password, env)
elif mode == "儲值獎金備註":
    _bonus_note_page.render(backend_email, backend_password, env)
elif mode == "LINE 通知產生器":
    _line_notice_page.render(backend_email, backend_password, env)
elif mode == "已成單預約完成通知":
    _completed_notice_page.render(backend_email, backend_password, env)
elif mode == "評價管理客訴":
    _rating_complaint_page.render(backend_email, backend_password, env)
elif mode == "評價管理預約下次服務":
    _next_appointment_page.render(backend_email, backend_password, env)
elif mode == "評價預約成單":
    _rating_booking_order_page.render(backend_email, backend_password, env)
elif mode == "整理姓名／電話連結":
    _sheet_link_page.render(backend_email, backend_password, env)
elif mode == "更新建議下次服務時間":
    _next_service_time_page.render(backend_email, backend_password, env)
elif mode == "會員手機查詢":
    _member_phone_lookup_page.render(backend_email, backend_password, env)
elif mode == "會員喜好設定":
    _member_preferences_page.render(backend_email, backend_password, env)
