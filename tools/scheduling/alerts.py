"""排程異常提醒（2026-12-01 Jenny）：異常時在 Mac 跳視窗，按「已處理」就不再跳。

流程：
  1. 雲端發現異常（排程失敗／逾時／結果有 ❌、工具包押金這類檢查出問題）→ add()：
     主控表「異常提醒」分頁記一列（同一天同一個功能只留一列，內容更新），並排入本機 Agent 跳視窗。
  2. Mac 跳視窗（tools/notify_popup.py --alert-id）：〔已處理〕〔稍後提醒〕〔前往處理〕。
     按「已處理」→ resolve()，這列標成已處理，不再跳。
  3. 沒按或按「稍後提醒」：Router 每 10 分鐘呼叫 repop()，跳出超過 1 小時還沒處理的再排一次。
     Mac 沒開時只排一次（「已排入」＝Y），不會一直堆。
  4. 同一個功能之後跑成功（例如 Tools App 補跑）→ resolve_key()，自動算已處理。

分頁是紀錄用，不用自己回填。
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path
from typing import Any, Callable, Optional
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

TZ = ZoneInfo("Asia/Taipei")
SHEET_NAME = "異常提醒"
HEADERS = ["ID", "建立時間", "功能代號", "標題", "內容", "狀態", "處理時間", "最後跳出", "已排入"]
OPEN, DONE = "未處理", "已處理"
REPOP_MINUTES = 60
COL = {name: chr(ord("A") + i) for i, name in enumerate(HEADERS)}


def _now() -> dt.datetime:
    return dt.datetime.now(TZ)


def _text(when: dt.datetime) -> str:
    return when.astimezone(TZ).strftime("%Y-%m-%d %H:%M:%S")


def _parse(text: str) -> Optional[dt.datetime]:
    try:
        return dt.datetime.strptime(str(text).strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ)
    except ValueError:
        return None


def _service(service=None, spreadsheet_id: str = "") -> tuple[Any, str]:
    if service is None or not spreadsheet_id:
        from tools.common.config_loader import get_master_spreadsheet_id, get_sheets_service

        service = service or get_sheets_service()
        spreadsheet_id = spreadsheet_id or get_master_spreadsheet_id()
    return service, spreadsheet_id


def _ensure(service, spreadsheet_id: str) -> None:
    from tools.local_agent_queue import _ensure_sheet

    _ensure_sheet(service, spreadsheet_id, SHEET_NAME, HEADERS)


def read_rows(service=None, spreadsheet_id: str = "") -> list[dict]:
    service, spreadsheet_id = _service(service, spreadsheet_id)
    _ensure(service, spreadsheet_id)
    values = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id, range=f"'{SHEET_NAME}'!A2:I").execute().get("values", [])
    rows = []
    for i, row in enumerate(values, start=2):
        item = dict(zip(HEADERS, list(row) + [""] * (len(HEADERS) - len(row))))
        item["_row"] = i
        rows.append(item)
    return rows


def _update(service, spreadsheet_id: str, row: int, fields: dict) -> None:
    data = [{"range": f"'{SHEET_NAME}'!{COL[k]}{row}", "values": [[v]]} for k, v in fields.items()]
    service.spreadsheets().values().batchUpdate(
        spreadsheetId=spreadsheet_id, body={"valueInputOption": "RAW", "data": data}).execute()


def _queue(alert_id: str, title: str, body: str, queue: Optional[Callable] = None) -> None:
    if queue is None:
        from tools.local_agent_queue import create_task

        def queue(params):
            create_task("notify.popup", params, created_by="異常提醒")
    queue({"title": title, "message": body, "alert_id": alert_id})


def add(key: str, title: str, body: str, *, now: Optional[dt.datetime] = None, service=None,
        spreadsheet_id: str = "", queue: Optional[Callable] = None, log: Callable[[str], None] = print,
        keep_existing: bool = False) -> str:
    """記一筆異常並排入 Mac 跳視窗；同一天同一個功能已有未處理的就更新內容（還沒跳過才再排）。回傳 ID。
    keep_existing：已有未處理的就不動（功能自己已經寫了更清楚的說明，例如 104 要登入）。"""
    now = now or _now()
    service, spreadsheet_id = _service(service, spreadsheet_id)
    alert_id = f"{now:%Y%m%d}-{key}"
    existing = next((r for r in read_rows(service, spreadsheet_id) if r["ID"] == alert_id), None)
    if existing and existing["狀態"] == OPEN and keep_existing:
        return alert_id
    if existing and existing["狀態"] == OPEN:
        _update(service, spreadsheet_id, existing["_row"], {"標題": title, "內容": body})
        if existing["已排入"] == "Y":
            return alert_id
        _update(service, spreadsheet_id, existing["_row"], {"已排入": "Y"})
    else:
        if existing:  # 今天已處理過又異常：重新開一筆
            alert_id = f"{alert_id}-{now:%H%M}"
        service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id, range=f"'{SHEET_NAME}'!A:I", valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": [[alert_id, _text(now), key, title, body, OPEN, "", "", "Y"]]}).execute()
    _queue(alert_id, title, body, queue)
    log(f"已排入 Mac 提醒視窗：{title}")
    return alert_id


def resolve(alert_id: str, *, now: Optional[dt.datetime] = None, service=None, spreadsheet_id: str = "") -> bool:
    """視窗按「已處理」。"""
    service, spreadsheet_id = _service(service, spreadsheet_id)
    for row in read_rows(service, spreadsheet_id):
        if row["ID"] == alert_id and row["狀態"] != DONE:
            _update(service, spreadsheet_id, row["_row"], {"狀態": DONE, "處理時間": _text(now or _now()),
                                                            "已排入": ""})
            return True
    return False


def resolve_key(key: str, *, now: Optional[dt.datetime] = None, service=None, spreadsheet_id: str = "",
                rows: Optional[list[dict]] = None) -> int:
    """同一個功能之後跑成功 → 這個功能未處理的異常都算已處理。"""
    service, spreadsheet_id = _service(service, spreadsheet_id)
    count = 0
    for row in rows if rows is not None else read_rows(service, spreadsheet_id):
        if row["功能代號"] == key and row["狀態"] == OPEN:
            _update(service, spreadsheet_id, row["_row"], {"狀態": DONE, "處理時間": _text(now or _now()) + "（重跑成功）",
                                                            "已排入": ""})
            count += 1
    return count


def is_open(alert_id: str, *, service=None, spreadsheet_id: str = "") -> bool:
    """Mac 要跳之前確認還沒處理（排入後才補跑成功的就不跳）；同時記「最後跳出」、清掉「已排入」。"""
    service, spreadsheet_id = _service(service, spreadsheet_id)
    for row in read_rows(service, spreadsheet_id):
        if row["ID"] == alert_id:
            if row["狀態"] != OPEN:
                return False
            _update(service, spreadsheet_id, row["_row"], {"最後跳出": _text(_now()), "已排入": ""})
            return True
    return False


def repop(*, now: Optional[dt.datetime] = None, service=None, spreadsheet_id: str = "",
          queue: Optional[Callable] = None, log: Callable[[str], None] = print) -> int:
    """跳出超過 1 小時還沒處理（也沒在排隊）的，再排一次。"""
    now = now or _now()
    service, spreadsheet_id = _service(service, spreadsheet_id)
    count = 0
    for row in read_rows(service, spreadsheet_id):
        if row["狀態"] != OPEN or row["已排入"] == "Y":
            continue
        last = _parse(row["最後跳出"]) or _parse(row["建立時間"])
        if last and now - last < dt.timedelta(minutes=REPOP_MINUTES):
            continue
        _update(service, spreadsheet_id, row["_row"], {"已排入": "Y"})
        _queue(row["ID"], row["標題"], row["內容"], queue)
        count += 1
    if count:
        log(f"異常提醒：再排入 {count} 個 Mac 視窗")
    return count


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="排程異常提醒")
    parser.add_argument("--resolve", default="", help="視窗按「已處理」：標成已處理")
    parser.add_argument("--repop", action="store_true", help="超過 1 小時還沒處理的再跳一次")
    args = parser.parse_args(argv)
    if args.resolve:
        print("已處理" if resolve(args.resolve) else "找不到或已處理過", flush=True)
    if args.repop:
        repop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
