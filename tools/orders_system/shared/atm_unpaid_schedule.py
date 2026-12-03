# -*- coding: utf-8 -*-
"""ATM 待付款清單同步（雲端排程，台北／台中）。

由 tool-system 的 Cloud Schedule Router 依主控表「排程設定」（功能代號 atm_unpaid）
派送 .github/workflows/atm-unpaid-schedule.yml。

2026-12-03 Jenny：原本 atm_unpaid 派送 tool-system 的 scheduled_atm_unpaid.yml，
跑的是 tool-system 裡 10/29 同步過去的舊版 memo_system/atm.py（order-system → tool-system
自動同步沒有開），11/07 起「ATM 待付款填入 ATM 工作表時 N＝清潔、O＝服務費用」一直沒生效。
改成直接在 order-system 跑（比照 atm_match_reconcile），永遠用 order-system main 的程式。

查詢、去重、貼上沿用 memo_system.atm.run_scheduled_unpaid_sync（與畫面、本機排程同一份）：
  - 訂購日期「前一個上班日～今天」的 ATM 待付款，整欄 J 去重；
  - 新增列 I:O 一次填齊（N 清潔、O 服務費用），P 貼上時間、T 待對帳；
  - 貼上後整理整張 ATM 分頁：N/O 兩欄都空白的舊列也補 清潔／服務費用。

order-system 是 public repo，Actions 紀錄任何人都看得到：逐筆訊息（客戶、訂單）不印出，
只印各區筆數；逐筆的查到／略過明細只寫進統一執行 Log（私人試算表）。
"""
from __future__ import annotations

import argparse
import contextlib
import io
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

TOOL_NAME = "ATM 待付款同步"
TZ = ZoneInfo("Asia/Taipei")


def summary_lines(result: dict) -> list[str]:
    lines = []
    for region, item in (result or {}).items():
        item = item or {}
        status = item.get("status_check") or {}
        normalized = item.get("normalized") or {}
        lines.append(
            f"{region}：新增 {item.get('pasted', 0)} 筆、略過重複 {item.get('skipped_duplicates', 0)} 筆、"
            f"已取消標記 {status.get('flagged', 0)} 筆、N/O 補值 {normalized.get('no_filled', 0)} 列"
        )
    return lines


def detail_for_log(detail_text: str, limit: int = 60) -> str:
    """從逐筆訊息挑出查到的訂單（「  - 」開頭）與略過／警告（⚠️／❌），寫進私人的執行 Log。"""
    picked = [
        line.strip() for line in str(detail_text or "").splitlines()
        if line.startswith("  - ") or "⚠️" in line or "❌" in line or "單張複查完成" in line
    ]
    if len(picked) > limit:
        picked = picked[:limit] + [f"…另有 {len(picked) - limit} 行"]
    return "\n".join(picked)


def _log(status: str, message: str) -> None:
    try:
        from shared.execution_log_service import log_execution

        log_execution(function_name=TOOL_NAME, area="台北／台中", run_type="排程",
                      status=status, message=message)
    except Exception:  # 記錄失敗不影響同步
        pass


def run(env: str = "prod", today: str | None = None) -> int:
    from memo_system import atm, memo

    # 一律指定環境：沒有 Streamlit secrets 的 ENV 時不能靠預設值（2026-11-05 曾連到測試後台）
    memo.set_env(env)
    today = today or datetime.now(TZ).date().isoformat()
    detail = io.StringIO()
    try:
        with contextlib.redirect_stdout(detail):
            result = atm.run_scheduled_unpaid_sync(date_until=today)
    except Exception as exc:
        print(f"❌ {TOOL_NAME}失敗：{exc}", flush=True)
        extra = detail_for_log(detail.getvalue())
        _log("失敗", str(exc) + (f"\n{extra}" if extra else ""))
        return 1
    lines = summary_lines(result)
    for line in lines:
        print(f"✅ {line}", flush=True)
    extra = detail_for_log(detail.getvalue())
    _log("成功", "；".join(lines) + (f"\n{extra}" if extra else ""))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=TOOL_NAME)
    parser.add_argument("--env", default="prod", choices=["prod", "dev"])
    parser.add_argument("--date", default="", help="以這天當作今天（YYYY-MM-DD，空白＝今天）")
    args = parser.parse_args(argv)
    return run(args.env, args.date.strip() or None)


if __name__ == "__main__":
    sys.exit(main())
