"""現金缺口「內勤薪資」：依 config/cash_gap_salary.yaml 的名單，從薪資單總表加總。

- 名單內地區：讀「YYYY地區薪資單總表》YYYY薪資總表」，A欄＝YYYY.MM 且 D欄在名單內的列，
  加總設定欄位（預設 AR＝公司負擔＋原底薪）。名單是空的 → 0（台中、新竹）。
- 試算月份在薪資總表找不到任何名單內的列（例如 2027 年檔還沒建）→ 改用
  fallback_period（目前 2026.12）那一期的列。
- 不在設定裡的地區 → 回傳 None，呼叫端維持原本的富邦／元大標籤算法。
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "cash_gap_salary.yaml"
COL_A, COL_D = 0, 3


def load_salary_config(path: Path = CONFIG_PATH) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    areas = {str(k): [str(n).strip() for n in (v or [])] for k, v in (data.get("areas") or {}).items()}
    return {
        "column": str(data.get("column") or "AR").strip().upper(),
        "fallback_period": str(data.get("fallback_period") or "").strip(),
        "areas": areas,
    }


def column_index(letters: str) -> int:
    """AR -> 43（0-based）"""
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch) - ord("A") + 1)
    return index - 1


def to_number(value: object) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value or "").replace(",", "").replace("$", "").strip()
    if text in ("", "-"):
        return 0.0
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()")
    try:
        number = float(text)
    except ValueError:
        return 0.0
    return -number if negative else number


def sum_staff_salary(values: list[list[object]], period: str, names: list[str], column: str) -> tuple[float, list[str]]:
    """回傳 (A欄＝period 且 D欄在 names 的列 column 欄加總, 找到的姓名)。"""
    col = column_index(column)
    wanted = set(names)
    total, found = 0.0, []
    for row in values:
        if len(row) <= COL_D:
            continue
        if str(row[COL_A]).strip() != period:
            continue
        name = str(row[COL_D]).strip()
        if name not in wanted:
            continue
        total += to_number(row[col] if col < len(row) else "")
        found.append(name)
    return total, found


def _payroll_values(area: str, year: int) -> list[list[object]]:
    from services.google_auth import get_drive_service, get_gspread_client
    from services.google_drive import DriveService
    from services.google_sheets import SheetsService
    from tools.staff_payroll._shared import open_area_summary

    summary = open_area_summary(DriveService(get_drive_service()), SheetsService(get_gspread_client()), year, area)
    return summary.worksheet(f"{year}薪資總表").get_all_values()


def configured_staff_salary(area: str, as_of: date, config: dict | None = None, reader=_payroll_values) -> float | None:
    """名單內地區回傳內勤薪資加總；不在設定裡回傳 None。"""
    config = config or load_salary_config()
    if area not in config["areas"]:
        return None
    names = config["areas"][area]
    if not names:
        return 0.0

    period = as_of.strftime("%Y.%m")
    try:
        total, found = sum_staff_salary(reader(area, as_of.year), period, names, config["column"])
    except FileNotFoundError:
        total, found = 0.0, []
    fallback = config["fallback_period"]
    if not found and fallback and fallback != period:
        period = fallback
        total, found = sum_staff_salary(reader(area, int(fallback[:4])), period, names, config["column"])
    if not found:
        raise ValueError(f"{area} 薪資總表找不到 {period} 的名單人員（{'、'.join(names)}）")
    missing = [n for n in names if n not in found]
    if missing:
        print(f"[cash_gap_salary] {area} {period} 薪資總表沒有：{'、'.join(missing)}（其餘照加總）")
    return total
