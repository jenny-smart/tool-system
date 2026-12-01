"""地區欄位預設值（2026-12-02 Jenny）：一律預設台北；只有【整合執行】清潔異動預設台北／台中／新竹／桃園。"""
from __future__ import annotations

from typing import Iterable

DEFAULT_AREA = "台北"
CHANGE_ORDER_DEFAULT_AREAS = ("台北", "台中", "新竹", "桃園")


def default_areas(options: Iterable[str], preferred: Iterable[str] = (DEFAULT_AREA,)) -> list[str]:
    """回傳 options 中屬於 preferred 的項目（依 preferred 順序）；都沒有時退回第一個選項。"""
    options = list(options)
    picked = [area for area in preferred if area in options]
    return picked or options[:1]
