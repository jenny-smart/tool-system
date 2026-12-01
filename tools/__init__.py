"""tools 套件。

2026-12-01 Jenny：雲端排程常撞到 Google Sheets 每分鐘讀寫上限（429），例如清潔異動每日檢查讀新竹／高雄失敗。
所有排程都是 `python -m tools.…` 執行，在這裡統一裝上 429 自動等待重試（gspread＋googleapiclient），
不用每支排程各自記得裝。Tools App、本機 Agent 原本就有裝，重複呼叫不會重複包。
"""
try:
    from services.google_api_retry import install_googleapiclient_retry, install_gspread_retry

    install_gspread_retry()
    install_googleapiclient_retry()
except Exception:  # 沒有 gspread／googleapiclient 的環境（例如部分測試）就略過
    pass
