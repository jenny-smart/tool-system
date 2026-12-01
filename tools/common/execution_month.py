"""月份欄位一律填「執行月份」（2026-12-02 Jenny）：12 月做的事就填 202612，預設本月；
功能實際處理的資料月份（多半是上個月）由程式換算並顯示在欄位下方，不用自己算。"""
from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

TW_TZ = ZoneInfo("Asia/Taipei")
LABEL = "執行月份（YYYYMM，預設本月）"


def current_month() -> str:
    return datetime.now(TW_TZ).strftime("%Y%m")


def is_month(value: str) -> bool:
    return bool(re.fullmatch(r"\d{4}(0[1-9]|1[0-2])", str(value or "").strip()))


def previous_month(month: str) -> str:
    year, mon = int(month[:4]), int(month[4:6])
    return f"{year - 1}12" if mon == 1 else f"{year}{mon - 1:02d}"


def fixed_expense_month(day=None) -> str:
    """固定費用的記帳月份＝執行月份；每月 1 日執行的是前一月（2026-12-02 Jenny）。"""
    day = day or datetime.now(TW_TZ).date()
    month = day.strftime("%Y%m")
    return previous_month(month) if day.day == 1 else month


def data_month(execution_month: str) -> str:
    """執行月份 → 要處理的資料月份（上個月）；格式不對回傳空字串。"""
    month = str(execution_month or "").strip()
    return previous_month(month) if is_month(month) else ""


def month_input(key: str, *, label: str = LABEL, what: str = "處理", container=None) -> tuple[str, str]:
    """畫「執行月份」輸入框（預設本月），回傳（執行月份, 資料月份＝上個月）；格式不對時資料月份是空字串。"""
    import streamlit as st

    target = container or st
    month = target.text_input(label, value=current_month(), key=key).strip()
    data = data_month(month)
    if data:
        target.caption(f"{what} {data[:4]}/{data[4:]} 的資料（執行月份的上個月）")
    elif month:
        target.caption("⚠️ 執行月份請輸入 YYYYMM，例如 202612")
    return month, data
