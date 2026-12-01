"""五個網站登入的共用模組（2026-12-02 Jenny）：各功能要登入時一律呼叫這裡，不再各自寫一份。

  lemon_backend  檸檬後台（requests 工作階段＋瀏覽器分頁；沒有驗證碼）
  cetustek       鯨躍發票（第一層入口＋第二層 EI，接續目前畫面）
  newebpay       藍新金流企業會員
  yuanta         元大企業網銀
  fubon          富邦企業網銀
  captcha        需要驗證碼時：游標放到驗證碼欄位、Chrome 視窗拉到最前面、Mac 通知＋提示音

這個檔不要 import 子模組（排程只用到檸檬後台時，不必載入 Playwright）。
"""
