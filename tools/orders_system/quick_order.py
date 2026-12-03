# ============================================================
# 檔名：quick_order.py
# 版本：v8.79
# 最後更新：2026-12-01
#
# Change Log
# v8.79
# - 訂單轉換第一段：後台修改日期只接受新日期該時段有人力的時段，原本先改日期、
#   改成功才勾檸檬人，新日期沒人有班就卡在「後台未改成功」。改成直接改不過時，
#   先替檸檬人勾新日期同時段班別（人數＝原訂單人數），再改一次；仍失敗就取消
#   本次補勾。換班後沒用到的補勾檸檬人也會取消勾班。
# v8.78
# - 訂單轉換有差額：只有退款才新增清潔異動；需加收（新訂單超過原訂單）不放清潔異動，
#   由新訂單直接向客人收款。
# v8.77
# - 舊客成單（既有地址）沒指定發票時，改沿用這支電話上一次訂單的發票設定（來源
#   順序同儲值金購買：儲值金→VIP→專業清潔，已付款且信用卡／ATM 的最近一筆），
#   不再落到預設二聯會員載具。查不到或出錯維持原預設；儲值金訂單不帶發票欄位。
# v8.76
# - 修正訂單轉換新單發票變成「二聯＋會員載具」：既有地址建單不會回傳上一張訂單
#   的發票設定，沒指定時一律落到預設。轉換第一段改解析原訂單A卡片的發票設定
#   （三聯式抬頭統編／二聯載具／捐贈），第二段建新單時帶入相同發票。儲值金訂單
#   不帶發票欄位，維持原行為；解析不到發票時維持原預設行為。
# v8.75
# - 訂單轉換第一段：班表未配班名單少辨識到幾位時不再整個停止換班（名單是可用人員
#   白名單，少辨識只會讓可用的人變少、不足時補勾檸檬人，不會動到其他客人的專員）；
#   畫面列出未辨識的標籤。另外改用區塊文字逐詞補解析。解析人數比畫面多才停止。
# v8.74
# - 訂單轉換有差額新增的清潔異動：加收列 R 欄（付款方式）改依原訂單付款方式
#   填入（ATM／信用卡；VIP 仍為儲值金）。付款方式（加收）或退款方式（退款）
#   是 ATM 時同步新增至同地區 ATM 工作表；非 ATM 不同步。
# v8.73
# - 訂單轉換第二段完成後有差額：新訂單合計少於原訂單A → 新增「異動服務退款」
#   （待退款／VIP 待返儲值金）；超過 → 新增「異動服務收款」（待收款／VIP 待扣
#   儲值金），直接寫入該地區清潔異動工作表，G 欄為原訂單A。有新單失敗時不寫。
# v8.72
# - 修正：班表該日該時段格子是空的（沒有灰底未配班區塊）時，視為未配班 0 人，
#   不再當成讀取失敗。原本訂單轉換第一段（改日期＋全部換檸檬人）遇到空白時段
#   會顯示「班表找不到…的未配班區塊」而停止，現在會照常去補勾檸檬人再換班。
# v8.71
# - 服務金額設定改存 Google Sheet「_服務金額設定」，重新部署不再遺失（原本退回
#   600／700，造成訂單轉換大掃除期間優惠券以 600 計）。
# - 訂單轉換第二段：優惠券與新單用同一計價等級。
# - 服務金額設定畫面改以「每2人1小時」輸入（內部仍存每人時單價）。
# - 折價券標題改為訂購人姓名＋金額；編碼前綴台北 tpe＋MMDD、台中 tai＋MMDD（訂購日）。
# - 合併訂單（訂單轉換、儲值金補價差）不再寫處理備註；只在客人備註註記
#   「訂單A＋訂單B合併X人X小時」，檸檬人訂單在客服備註 **X-X** 後加註「檸檬人勿動」。
# - 儲值金補價差第二段（客付補差價單）：年節期間（服務金額設定的大掃除
#   PART1／PART2）總金額一律以一般客（非VIP）單價計，例：2026 第二階段
#   VIP 4275、一般客 4650 → 補差價單以 4650 計。第一段儲值金清零單不變。
# v8.71
# - 取消 v8.70 代約地址：補勾檸檬人後重查仍沒有時段就直接失敗、不送出訂單，
#   不再改用「台北市大安區信義路四段210號4樓」約。
# v8.70
# - 客人地址不在服務區域（補勾檸檬人後重查仍沒有時段）：本次補勾的檸檬人取消，
#   改用「台北市大安區信義路四段210號4樓」約，成立訂單後再到訂單修改頁把地址
#   （含服務區域、經緯度）改回客人地址；畫面提醒車馬費依代約地址計算。
# v8.69
# - fetch_rating_next_appointments 每筆多帶「評價時間」（含時分秒），供上班日 07:20
#   評價預約排程（shared/rating_schedule.py）依「前一上班日 07:00～今天 07:00」篩選。
# v8.68
# - 本次補勾的檸檬人當次用完：成單後仍在班表「未配班」的檸檬人（或訂單失敗時
#   全部）立即取消勾班，不留到下次（shared/cleaner_shift.release_unused_lemon_shifts）。
# - 依查詢班表缺額補檸檬人後仍查無時段，才一次多補 1 位，最多補到需要人數。
# v8.67
# - 自動補檸檬人：先用查詢班表（依客人地址）看該時段可派幾人，只補缺的人數
#   （與批次共用 shared/cleaner_shift.lemon_shortfall）。
# - 自動補檸檬人：已勾班／衝突時自動換下一位直到補滿，失敗訊息只顯示
#   統計（已檢查幾位、幾位已有班），不再逐位列出。
# - 修正當天沒有檸檬人勾班卻被判成「已勾班」的誤判（見 shared/cleaner_shift.py）。
# v8.66
# - 修正新客、建了會員但沒成單的客人、舊客新地址全部無法成單
#   （後台班表回覆：[]）：v8.65 起地址流程完全不查服務區域，會員地址
#   清單沒有該地址時 area_id／company_id／lat／lng 都是空的，後台
#   get_section 因此回傳空班表。
# - 改為比照後台手動成單：會員既有地址有服務區域就直接沿用；沒有時
#   先用座標＋查詢地址（check_contain）補區域，查不到再用後台原生
#   「查詢地址」按鈕補，送單時後台會以新地址建立。
# - 仍查不到服務區域時直接停止並列出原因，不套用預設區域。
# v8.65
# - 成單與訂單轉換增加「已被其他重疊訂單占用」人力保護：
#   不再直接信任 schedule/edit 或 get_section 列出的候選人員，
#   必須同時出現在班表灰底「未配班」名單，並通過同日重疊訂單核對。
# - 訂單轉換、混合配班與共用建單核心在寫入前會再次查核；
#   後台登入失效、占用查詢失敗或找不到目標訂單時一律停止，
#   不送出建單／換班 POST。
# v8.64
# - 多筆合併訂單若有不同服務地址，改為在每筆服務時間下方顯示
#   該筆地址，不再停止產生訊息，也不再只顯示第一筆地址。
# v8.63
# - LINE 通知產生器合併多筆訂單前，先逐筆核對服務地址。若地址
#   不同，停止產生合併訊息並列出每筆訂單的地址，避免誤用第一筆
#   訂單地址；客服確認後可改為每行一筆，分別產生通知。
# v8.62
# - 修正合併多個不同服務日期的儲值金／VIP 訂單 LINE 通知：combined_period
#   已包含每筆完整日期，訊息範本不再額外加上第一筆日期，避免第一行日期重複。
# v8.61
# - 新客建單的日期／時段查班表流程改為與舊客一致：使用
#   /booking/single 的 token，先送完整服務表單到 calculate_hour，再將
#   hour/price/price_vvip/fare 回填後查 get_section，避免同資料舊客
#   查得到專員、新客卻因 payload 不完整而被判定無班表。
# v8.59
# - 所有建單的人力判斷必須來自後台回覆的「同日期＋完整同時段」名單；
#   人數不足即停止，不得用短時段或自行推算放行。
# v8.58
# - 修正新客建單班表誤判：get_section 改送完整服務資料，避免已選
#   09:00-12:00 卻回傳 09:00-11:00，導致有人力被判成 0 人。
# - 自動補檸檬人後必須重查到正確時段且人數足夠才可送單，不再因
#   「補班動作成功」就繞過班表驗證。
# - 新客勾選自動補檸檬人時，建單後必須實際把本單換成檸檬人；
#   置換失敗會明確警示，不再顯示為檸檬人成功。
# v8.57
# - 批次／舊客／新客／訂單轉換／儲值金補價差恢復「自動補檸檬人」
#   可選開關。安全保護保留：專員當日只要已有任何班別，補班程式就跳過，
#   不會去動其他客人已配班的專員。
# v8.56
# - 排班安全規則擴大到批次建單、舊客建單、新客建單、訂單轉換與
#   儲值金補價差：這些流程一律禁止自動新增或改寫專員班表，
#   只能使用後台當下已有的可用人力；人力不足就停止。
# - 補班底層增加保護：檸檬人當日只要已有任何班別，就不得寫入新班別，
#   避免動到本來已配班的人員。
# v8.55
# - 訂單轉換安全修正：舊單A與新單B都不得呼叫自動補檸檬人班表，
#   只能使用後台當下已有的可用班表。若人力不足就停止並提示手動處理，
#   避免轉換流程改動「未配班」名單或已配班人員的班別。
# v8.54
# - 修正新客建單／舊客新地址：客人地址已明確寫縣市＋行政區時，只採用地址
#   本身拆出的行政區下拉值；check_contain 僅用來補服務區域必要欄位，不再拿
#   回傳區域名稱覆蓋或否定客人填的行政區。只有客人沒寫行政區時，才用
#   check_contain 回傳值補行政區，補不到就停下。
# v8.53
# - 修正舊客建單價格仍沿用後台 calculate_hour 回傳金額，造成 3人4小時平日
#   12人時被算成 10800。舊客與新客統一用固定公式：平日每人時600、週末
#   每人時700；送後台時反推未稅 price 欄位，避免後台再乘稅後金額跑掉。
# v8.52
# - 修正 _build_purchase_edit_payload_from_page 誤塞 _method=PUT，導致
#   _update_order_invoice_no_text／_update_order_note 呼叫 /purchase/edit/{id}
#   一律回 HTTP 405（訂單修改頁的表單本來就是純 POST，沒有 _method 欄位，
#   後台也沒註冊 PUT 路由）。移除這個誤塞的欄位，改回純 POST。
# v8.51
# - 訂單轉換第二段／儲值金補價差第二段：總金額扣車馬費為 0 時，改回呼叫
#   _mark_order_as_paid 自動標記已付款（v8.47 一度改成只註記發票不改付款
#   狀態，現依客服確認改回兩個動作都要做：標記已付款＋發票號碼欄註記
#   「不開立發票」）。
# - build_line_message：折抵後金額（price／customer_due）為 0 時，信用卡
#   分支不再顯示刷卡連結，ATM 分支不再顯示匯款帳號資訊，兩者都改顯示
#   「本次費用已由優惠券全額折抵，無需另行付款/匯款」，避免客人誤會還要
#   再付一次錢。
# v8.50
# - 修正 build_line_message：ATM「轉帳金額」跟信用卡「服務金額」這兩行，
#   原本不管優惠券折抵多少，一律顯示折抵前的原始訂單金額（訂單轉換／
#   儲值金補價差用優惠券折掉大半後，LINE 訊息卻還是要客人匯全額）。
#   改成只要呼叫端有算出 customer_due（折抵後客人實際待付金額），就一律
#   顯示 customer_due。
# - convert_order_stage2_create_new_orders：order_result 補上 customer_due
#   欄位，讓 build_line_message 實際拿得到折抵後金額（原本只算出來卻沒有
#   塞進 order_result，等於白算）。
# - stored_value_makeup_create_paid_order：custom_amount_line 改用
#   service_due（總金額扣車馬費後、已反映優惠券折抵的真正待付金額）取代
#   原本錯用的訂單原始金額，同時補上 customer_due 欄位。
# v8.49
# - 訂單轉換第二段（convert_order_stage2_create_new_orders）：新單配班的
#   allow_auto_lemon_shift 原本寫死 True，客服無法個別關閉；改成讀每筆
#   new_orders[i].get("allow_lemon", True)，預設維持原行為（True），但可
#   針對個別新單關閉「無人力時自動補檸檬人」。
# v8.48
# - 移除新單成單時可能把地址誤判成大安區的區域查詢/預設 fallback：
#   不再用 geocode 猜行政區、不再用 area_id=25/company_id=1 當預設值；
#   舊客既有地址優先使用會員地址已存的 area_id/company_id，新地址若後台
#   check_contain 查不到明確區域就直接擋下，不靜默套用大安區。
# v8.47
# - 訂單轉換與儲值金補價差建立新單後，若「總金額扣除車馬費」等於 0，
#   僅在訂單修改頁的發票號碼欄註記「不開立發票」，不再呼叫 set_success
#   改付款狀態，也不動加收/待退等其他欄位。若仍大於 0，付款與發票皆不動。
# v8.46
# - 訂單轉換與儲值金補價差建立新單後，會先回查後台訂單卡片，以「總金額
#   扣除車馬費」判斷實際服務待收金額；只有等於 0 時才自動標記已付款並在
#   發票號碼欄標註「不開立發票」。若不為 0，保留待付款與正常發票狀態，
#   避免仍有客付差額時被誤標成已付款/不開發票。
# v8.45
# - fetch_rating_next_appointments 改成用完整評價時間戳記（含時分秒）由舊到
#   新排序，符合畫面「評價日期愈新在愈下方」的要求（原本沿用後台頁面本身
#   「愈新在愈上面」的排序，且只用日期排序，同一天多筆時順序不精準）。
# v8.44
# - 新增 _fetch_line_url_for_order_no：直接在原始 HTML 裡找對應訂單編號的
#   <tr>，抓出裡面 chat.line.biz 的連結網址（extract_order_cards_from_purchase_html
#   把 HTML 轉純文字時會把 href 弄丟，只剩下顯示文字「LINE」，所以需要另外
#   抓）。fetch_rating_next_appointments 現在每筆都會多帶一個 LINE 網址欄位。
# v8.43
# - 修正 fetch_rating_next_appointments 漏抓迄日當天資料的 bug：後台
#   /rating 的 date_e 篩選似乎是用「當天00:00:00」比對評價的完整時間戳記，
#   導致迄日當天稍晚時間的評價被排除。改成送給後台的 date_e 多加一天當
#   緩衝，抓回資料後再用本地解析出的實際評價日期重新過濾回正確區間。
# v8.42
# - 新功能：整理預約下次服務。新增 fetch_rating_next_appointments，搜尋
#   /rating 評價日期區間內有勾選預約下次服務的評價，回頭查每筆訂單抓出
#   電話/地址/服務日期時數/人數，組成「評價日期／姓名／電話／地址／
#   預約下次日期／預約下次時間／服務日期及時間／服務人數」的整理名單。
# v8.41
# - 「查無班表或人數不足」的擋單訊息加上除錯資訊（area_id/company_id/
#   get_section 原始回應前300字），方便比對排班頁畫面看到的人力跟系統
#   查詢班表時用的區域是否一致。
# v8.40
# - 新客建單時查到電話其實已是舊客會員，新增 existing_member_warning 提醒
#   （不再默默沿用舊會員資料，完全不告知客服）。
# - 舊客可以約新地址：quick_create_order／quick_check_available_slots
#   原本地址不在會員既有清單裡就直接擋單，現在改成當新地址處理（跟新客
#   建單新地址邏輯一致，用 geocode + check_contain 動態算區域）。
# - quick_create_order 補上跟新客流程一致的 address_mismatch_warning
#   （比對後台實際存的地址跟送出地址是否一致）。
# - 修正 check_contain 參數名稱打錯的 bug：新客新地址那段原本送
#   member_id/clean_type_id（snake_case），後台實際要的是
#   memberId/cleanTypeId（camelCase，比對後台原始頁面 JS 確認），打錯導致
#   後台永遠收不到正確參數、查無區域。
# - LINE通知服務名稱不再寫死「居家清潔」，改成依 clean_type_id／訂單卡片
#   文字動態代入正確服務名稱（build_line_message 新增 CLEAN_TYPE_NAME_MAP；
#   用訂單編號查詢時新增 _extract_service_type_label 直接從卡片文字判斷）。
# - 儲值金購買 LINE 訊息（信用卡/ATM）原本 6 段文字全部黏在一起，補上段落
#   空行。
# 舊版：v8.39（最後更新誤植為 2026-07-10，今天實際日期為 2026-07-07）
# - 修正合併訂單 LINE 訊息重複顯示人時的 bug：_format_period_display 本身
#   就會組好「（Ｎ人Ｍ小時），共X人時」的完整格式，之前又手動在後面重複
#   加了一次同樣的文字，導致實際服務時間那行出現兩次一樣的人時說明。
#   訂單轉換跟儲值金補價差都有這個問題，已一併修正。
# v8.38
# - build_line_message 新增 merged_service_time_line／hide_amount_line／
#   custom_amount_line 三個可選欄位，讓呼叫端可以客製化「服務時間」那行
#   跟「服務金額」那行，不用整段複製一份範本改。
# - 訂單轉換（convert_order_stage2_create_new_orders）：每筆新訂單 LINE
#   訊息改成「原訂單A＋新訂單B 合併訂單」格式，另起一行顯示新訂單真正的
#   服務時間，並且不顯示服務金額（新訂單是優惠券折抵成0，顯示金額容易讓
#   客人誤會）。
# - 儲值金補價差（stored_value_makeup_create_paid_order）：LINE 訊息同樣
#   改成「儲值金歸零訂單＋補價差訂單 合併訂單」格式，但服務金額這行要
#   顯示，並註明「已扣除儲值金餘額$XXXX」。
# v8.37
# - convert_order_stage2_create_new_orders 補上跟儲值金補價差第二段一致的
#   動作：每筆新訂單建立後標記為已付款（_mark_order_as_paid）、發票號碼
#   欄位標註「不開立發票」（_update_order_invoice_no_text）。之前這兩個
#   動作只有儲值金補價差有做，訂單轉換漏掉了。
# v8.36
# - 發票欄位標註文字改成「不開立發票」（原本寫「不用開發票」），跟後台實際
#   顯示格式一致，已用真實訂單驗證過（訂單列表會直接顯示「發票：不開立
#   發票」）。
# - 訂單轉換改成跟儲值金補價差一樣的分階段介面，新增
#   convert_order_stage1_reassign_original（第一段：把原訂單A的服務日期
#   改到指定新日期，並一律自動補檸檬人排班，不用客服勾選，此單必須全是
#   檸檬人）跟 convert_order_stage2_create_new_orders（第二段：用第一段
#   結果建折價券＋建新訂單，並比對原訂單A金額跟新訂單合計是否一致，有差額
#   會在 ph_warning 明確標示）。原本一次到位的 convert_order_multi 保留
#   （內部改成呼叫 stage1+stage2），維持向下相容。
# v8.35
# - 找到「儲值金訂單付款方式空白、卡在待付款」的真正根因：實際查看
#   /booking/stored_value_routine 頁面原始 HTML 後發現，這個頁面本身「有」
#   payway 欄位，只是選項只有一個「儲值金」（<option value="4">儲值金
#   </option>），而且是 required 必填 select。_build_booking_submit_data
#   之前誤以為這個頁面完全不需要 payway 而把它整個拿掉，導致送給後台的
#   表單缺少必填欄位——這才是真正原因，不是 v8.35 之前懷疑的 token 來源
#   問題（token 那個修正本身沒有錯，只是不是這次的根因，予以保留）。
#   修法：儲值金訂單改成固定送 payway=4，其餘發票相關欄位（這個頁面本來
#   就沒有）維持移除。已用單元測試確認送出的資料正確包含 payway=4。
# v8.34
# - 依客服重新確認的儲值金補價差完整流程，補齊三個缺漏：
#   1. 第一段（儲值金清零單）換人為檸檬人時，原本沒開 allow_auto_lemon_shift，
#      排班頁若當下沒有現成檸檬人可換就會直接失敗，不符合「此單必須全是
#      檸檬人」的規定。改成強制開啟，補不到才會顯示失敗訊息。
#   2. 新增 _mark_order_as_paid：第二段（客付補價差單）建立後呼叫後台
#      /purchase/set_success/{id} 標記為已付款，不能讓它卡在待付款狀態
#      （這張單全額用優惠券折抵，客人本來就不需要再實際付款）。
#   3. 新增 _update_order_invoice_no_text：第二段建立後把訂單編輯頁的
#      「發票號碼」欄位標註成「不用開發票」，避免財務誤以為漏開發票。
# v8.33
# - 修正重大 bug：儲值金訂單（payway=儲值金）建單時，如果地址檢查
#   （check_contain）用 stored_value_routine 頁面的 token 失敗，v8.5 加的
#   備援邏輯會向 /booking/single 借一個 token 重試，成功後把 token 變數
#   永久換成借來的那個——但後面正式送出建單時也繼續沿用這個借來的 token，
#   導致送到 /booking/stored_value_routine 的請求帶著 /booking/single 頁面
#   發出的 token，後台可能因此誤判、出現付款方式空白、訂單卡在待付款、
#   儲值金沒有真的被扣除的情況（實際案例：TT00212129）。
#   修法：不管前面 check_contain 階段借用過哪個網址的 token，正式送出建單
#   前一律重新跟「這筆訂單實際要用的建單網址」（依 payway 對應，儲值金訂單
#   就是 /booking/stored_value_routine）要一個乾淨的 token。
# v8.32
# - 儲值金補價差（stored_value_makeup_create_stored_order/create_paid_order）
#   人數不夠時，改成自動補檸檬人排班（allow_auto_lemon_shift=True 寫死），
#   不用客服另外勾選，補不到才會被 quick_create_order 擋單。之前這兩個函式
#   完全沒有自動補檸檬人的參數，人數不夠一定會直接被 v8.31 的擋單邏輯擋下。
# v8.31
# - 修正重大規則漏洞：查無班表或人數不足時，quick_create_order（舊客快速
#   建單）跟 quick_create_new_customer_order（新客資料拆解）之前都會「仍
#   嘗試建單」，只在畫面標記「（待配班）」或直接靜默略過（except: pass），
#   等於人力不足的訂單照樣成單，不符合「不論服務日期遠近，人數不夠一律
#   不能成單」的業務規則。現在改成：查完班表（含允許時的自動補檸檬人重查）
#   後，只要人數還是不夠，直接 raise Exception 擋單，不會送出訂單。
#   訂單轉換（convert_order/convert_order_multi）跟儲值金補價差都是呼叫
#   quick_create_order 建單，自動一併套用這個修正，不用另外改。
# - quick_create_new_customer_order 補上建單成功後的實際專員名字（"staff"
#   欄位），原本完全沒有回傳這個資訊。
# v8.30
# - 修正 _parse_invoice_details_from_block 解析手機載具/自然人憑證時，把
#   開頭的「/」去掉了（例如「/HWHMPF6」解析成「HWHMPF6」）。台灣手機條碼
#   載具本來就是「/」開頭的格式，送出去的 carrier_info 要保留這個「/」，
#   不然送到後台的載具號碼會是錯的。已修正為保留開頭的「/」。
# v8.29
# - 修正「儲值金購買」建出來的訂單完全沒有姓名/Email 的問題：後台
#   /booking/stored_value 表單裡「會員姓名/會員帳號/市內電話」雖然是唯讀
#   （readonly）欄位，但仍然是 name="name"/"email"/"tel" 的 input，送出
#   表單時一樣會帶上這三個值。create_stored_value_purchase_order 雖然有
#   呼叫查詢會員 API 拿到姓名/Email，卻忘記把這三個欄位放進最後送出的
#   post_data，導致建出來的訂單姓名/Email 都是空的。已補上。
# v8.28
# - 修正查詢優先順序：改成嚴格依序查（儲值金 → 查不到才查VIP → 查不到才查
#   專業清潔），不是把儲值金跟VIP兩類合併起來比日期取最新一筆（v8.27 誤解
#   了客服要的優先順序，這次改正）。
# - 新增 _pick_block_with_real_payway：每個類別裡都只採用付款方式真的是
#   「信用卡」或「ATM」的訂單，跳過付款方式是「儲值金」的訂單——那種是用
#   既有餘額折抵消費，不是真正付款，也不會有發票，不能拿來當範本。如果
#   該類別最新一筆剛好是儲值金折抵，會繼續往下找同類別裡次新、且付款方式
#   是信用卡/ATM 的那一筆，不會直接放棄整個類別。
#   已用「儲值金類別直接命中」「儲值金類別最新一筆是折抵、跳過選次新」
#   「儲值金類別查無、改查VIP」三種情境測試過，結果都正確。
# - search_debug 補上 skipped_stored_value_payway，記錄哪些訂單因為付款
#   方式是儲值金被跳過，畫面會另外用表格顯示。
# v8.26
# - 重新設計「儲值金購買」查詢會員歷史付款方式/發票的邏輯：改用後台「購買
#   項目」(buy=vip/5/1) + 「付款狀態」(purchase_status=已付款) 伺服器端篩選
#   直接查，不再用「只篩電話、查全部訂單、自己在前端分類」的做法。
#   　根因：後台訂單列表預設一頁只有 20 筆，只用電話篩選（沒指定購買項目）
#   　時，訂單量大的客戶很容易一頁就被一般清潔訂單佔滿，真正要找的 VIP／
#   　儲值金購買訂單被擠到第二頁以後，程式只抓第一頁，就會誤判成「查無
#   　資料」——這正是「康健診所」這種常態下單客戶一直查不到的真正原因。
#   VIP／儲值金兩類會一起比對「建立時間」找真正最新的一筆，不是固定優先
#   哪一類；都找不到才查專業清潔。用康健診所真實訂單資料（三筆已付款儲值金
#   購買訂單）驗證過，能正確選到最新一筆並取出正確的付款方式/發票設定。
# - search_debug 改成記錄「依序查了哪些類別、各查到幾筆、有哪些訂單編號」，
#   查無資料時可以直接看出是哪個環節查不到，不用再靠反覆截圖排查。
# v8.25
# - 「儲值金購買」查不到會員過去訂單設定時，不再只顯示一句「查無資料」，
#   改成把實際查詢過程回傳出來（HTTP 狀態碼、這支電話查到幾張訂單卡片、
#   每張卡片的訂單編號/分類結果/是否算已付款），交由畫面用表格顯示。
#   這樣往後如果又查不到，可以直接從畫面上的表格判斷是「後台真的查不到
#   任何訂單」還是「查得到訂單但分類/已付款判斷有誤判」，不用再靠反覆
#   猜測跟來回截圖排查。
# v8.24
# - 修正「儲值金購買」一直查不到會員過去訂單設定的真正根因：
#   _find_payway_invoice_source_for_stored_value 跟 _fetch_latest_stored_
#   value_order_no 裡查詢 /purchase 用的是裸的 `PURCHASE_URL`，但這個名稱在
#   quick_order.py 裡從沒被 import 過（全部其他地方都是用 `orders.PURCHASE_URL`，
#   因為它是依環境 dev/prod 動態設定的）。這會直接丟出 NameError，但剛好被
#   函式自己的 `except Exception:` 整個吞掉，才會靜默顯示「查無資料」而不是
#   報錯，很難察覺。已全部改成 `orders.PURCHASE_URL`。
# - 依客服提供的精確規則調整搜尋範圍：
#   1. 只採用「付款狀態：已付款」的訂單當範本，未付款的訂單一律不採用。
#   2. 找不到 VIP/儲值金購買訂單時，退回的「一般服務訂單」精準限定為
#      「專業清潔」類別（居家清潔/辦公室清潔/裝修細清/大掃除/搬出清潔/
#      搬入清潔），不是任何非 VIP/儲值金的訂單都算數。
#   已用實際訂單資料（VIP券兩筆已付款訂單、信用卡、二聯式會員載具）驗證過，
#   結果正確。
# v8.23
# - 修正「儲值金購買」查不到會員過去 VIP/儲值金/一般服務訂單設定的問題：
#   _find_payway_invoice_source_for_stored_value 跟 _fetch_latest_stored_
#   value_order_no 查詢 /purchase 時，原本只送 {"phone": ...} 單一參數，
#   跟後台搜尋表單瀏覽器實際送出的參數（所有欄位都會帶上，只是空字串）不同，
#   可能觸發後台不同的預設篩選邏輯（例如自動套用當月日期區間），導致查到的
#   結果比預期少甚至查無資料。現在統一改用既有的
#   PURCHASE_FILTER_PARAMS_TEMPLATE 當底，只覆蓋真正要篩選的欄位。
# v8.22
# - 修正 create_stored_value_purchase_order 執行時報錯
#   「name 'BeautifulSoup' is not defined」：quick_order.py 過去都是透過
#   orders 模組的函式間接處理 HTML，從沒有直接用過 BeautifulSoup，這次新增的
#   儲值金購買建單功能是第一個直接呼叫 BeautifulSoup 解析 /booking/stored_value
#   頁面 token 的地方，但漏加 import。已補上 `from bs4 import BeautifulSoup`。
# v8.21
# - 新增「儲值金購買」自動建單功能（create_stored_value_purchase_order），
#   對應後台 /booking/stored_value（代客預訂-VIP儲值金）頁面，客人自己買/
#   儲值一筆金額，用信用卡或ATM付款。
#   付款方式/發票資訊依客服指定的優先順序自動判斷，不用手動選：
#   1. 這支電話最近一次 VIP 購買或儲值金購買訂單的付款方式/發票設定
#      （新增 _classify_order_block_type，鎖定「建立時間」那一行的下一行
#      判斷購買項目類型，避免誤抓客服/財務備註裡出現的「VIP」字樣）。
#   2. 都找不到才退回最近一次一般服務訂單的設定。
#   3. 都找不到就不會自動送出，回傳 need_manual_confirm，交由客服人工確認。
#   新增 _parse_invoice_details_from_block 解析二聯式/三聯式/捐贈發票的明細
#   （會員載具/手機載具/自然人憑證/紙本、公司抬頭統編、捐贈碼）。
#   建立成功後會嘗試用 build_stored_value_purchase_message 產生對應的 LINE
#   通知訊息。地區＝登入帳號本身所屬地區，對應 companyId（台北=1/桃園=2/
#   新竹=3/台中=4）。
# v8.20
# - 修正台中 ATM 儲值金購買範本：v8.19 我誤植成一份自己猜測的「方案說明」條列
#   式文案，跟客服提供的正確版本完全不同。現在改成台北／台中共用同一個骨架
#   （跟一般 ATM 訂單一樣，先講儲值金額/贈購物金，再附匯款帳戶資訊），只換
#   銀行戶名/代碼/帳號（台中為：泳檬有限公司／台北富邦銀行(012)-營業部／
#   00200102520512），轉帳金額一律依訂單實際金額帶入，不寫死。
# v8.19
# - 新增「儲值金購買」訂單的 LINE 通知專用範本（信用卡／ATM-台北／ATM-台中
#   三種），跟一般清潔服務訂單完全分開處理：客人買/儲值金額本身用信用卡或
#   ATM 付款，訂單沒有服務日期/地址，原本套用一般範本會出錯或格式不對。
#   新增 _extract_stored_value_purchase_info 直接從訂單內容裡「儲值金-台北
#   (儲值金50,000贈購物金2,500)」這段文字解析出區域/金額/贈購物金，不使用
#   寫死的金額對照表，任何金額組合都能正確解析、不用之後再改 code。
#   build_line_message_from_order_no 會優先判斷是否為儲值金購買訂單，是的話
#   直接用專用範本；build_combined_line_message_from_order_nos 若合併清單中
#   出現儲值金購買訂單則直接擋下，提示改用單筆查詢（合併多筆沒有意義）。
# v8.14
# - 拿掉 _lookup_district_via_geocode 裡的 Nominatim（OpenStreetMap）免費備援：
#   實測發現它在台灣的行政區判斷常常不準（例如把「羅斯福路二段」誤判成大安區，
#   實際上是中正區）。猜錯比不猜更糟——猜錯的區域會被我們送出去，之後後台存的
#   地址剛好跟猜的一樣，address_mismatch_warning 反而抓不到這個錯誤。現在只用
#   準確度高很多的 Google 地理編碼 API；沒有金鑰或查詢失敗就不猜，維持原地址，
#   交由既有的地址比對警示去抓後續落差。
# v8.13
# - 新增訂單編號重複偵測（_check_order_no_duplicate）：quick_create_order 與
#   quick_create_new_customer_order 建單成功後，會用「訂單編號」篩選查詢後台
#   訂單列表，若同一個訂單編號查到一張以上的訂單卡片，代表後台產生了重複的
#   訂單編號，回傳值加上 order_no_duplicated / order_no_duplicate_count /
#   duplicate_order_warning，供畫面用提醒視窗警示客服。
# - 查無班表時是否自動勾檸檬人排班，改為必須明確開啟才會執行（新增
#   allow_auto_lemon_shift 參數，預設 False）：
#   quick_create_order、quick_create_new_customer_order、
#   assign_lemon_cleaners_to_order、_assign_mixed_cleaners_to_order、
#   convert_order、convert_order_multi 皆新增此參數並貫穿內部呼叫。
#   預設不再「查不到班表就自動勾檸檬人」，必須客服在畫面上勾選才會執行；
#   未開啟時查無可換班檸檬人會直接回傳明確訊息，不會靜默嘗試自動勾班。
# v8.12
# - 重寫 parse_new_customer_text：
#   1. 不管客人貼上的文字有沒有「訂購人姓名：」等標籤，都能辨識姓名/電話/Email/
#      地址/坪數/付款方式（無標籤格式支援一行一個欄位，依序姓名/電話/Email/地址/
#      坪數/付款方式/備註）。
#   2. 標籤與冒號之間允許有空白（例如「室內坪數 :45」），修正原本因為多一個空白
#      就抓不到值的問題。
#   3. 付款方式支援「信用卡 / 轉帳匯款 擇一　轉帳」這種列出選項＋客人實際填寫
#      答案的格式，取「擇一」之後的內容判斷，不會誤判成說明文字列出的所有選項。
#   4. 付款方式完全判斷不出來時，payway 回傳空字串並將 need_ask_payway 設為
#      True，不再默默預設成信用卡，交由畫面請客服手動選擇。
#   5. 發票載具/統編偵測不到明確填寫值時（例如只有說明文字）carrier/company_no
#      皆為空字串，維持「未填則走會員載具」的既有預設行為。
# v8.11
# - 修正新客建單（quick_create_new_customer_order）地址被誤標成錯誤區域（例如
#   一律變成「大安區」）的根因：新地址查詢區域時（check_contain）原本 lat/lng
#   永遠送空字串，未先呼叫 geocode_address 取得經緯度，導致 check_contain 查無
#   正確結果，area_id 掉進寫死的 fallback "25"（該編號在後台對應到錯誤區域）。
#   現在改為先 geocode 取得經緯度再查詢，且查無正確 area_id 時直接丟出明確錯誤，
#   不再默默套用可能錯誤的固定值。此問題只影響全新地址（會員從未購買過的地址），
#   後台手動建單或既有地址不受影響，符合實際觀察到的現象。
# v8.9
# - quick_create_new_customer_order 建單後回查同時比對地址：若後台實際地址與我們
#   送出的地址不同（例如後台自動判斷區域時加了不正確的市/區前綴，如「台北市大安區」
#   被疊加在正確地址前面），回傳值加上 address_mismatch_warning 與
#   backend_actual_address，供畫面顯示警示。此類地址被後台改動的情況經確認並非
#   本系統送出資料有誤，而是後台端自身的地址正規化行為，此警示用於即時發現、
#   方便回報或至後台手動修正。
# v8.7
# - quick_create_new_customer_order 新增建單後回查後台實際金額並與人時公式
#   （600平日/700週末 × 人時，不含車馬費）比對；若後台實際金額不同，回傳值加上
#   price_mismatch_warning 與 backend_actual_amount，供畫面顯示警示，方便立即發現
#   金額被後台依坪數/房間數等另行計價覆蓋的情況。
# v8.6
# - 修正 _build_combined_period_display：單筆訂單合併時不再重複附加「，共X人時」
#   （原本每筆訂單自帶一次人時小計，加總後又整體附加一次，單筆時造成完全重複顯示）。
# - quick_create_new_customer_order 回傳值補齊 date/period/region/fare/service_amount/
#   actual_period 等 build_line_message 需要的欄位，避免呼叫端組 LINE 訊息時 KeyError
#   或缺少地址所屬區域資訊。
# - 新增 _fix_address_district_order 與 _lookup_district_via_geocode：新客地址若完全缺少
#   行政區（區/鄉/鎮），會嘗試查詢並補在「市/縣」之後；若地址本身區域順序錯誤
#   （例如「大安區台北市...」），會自動對調為「台北市大安區...」。查詢失敗不會擋住建單。
# v8.5
# - 新增 _fetch_csrf_from_url：儲值金訂單地址檢查（check_contain）失敗時，
#   改向 /booking/single 借一個可靠的 CSRF token 重試，不影響 orders.BOOKING_URL。
# - _build_booking_submit_data：儲值金訂單不再帶 payway/invoice_type/carrier_type_id/
#   carrier_info/company_title/company_no/donate_code 等付款與發票欄位。
# - quick_create_order：新增 _booking_balance_error，偵測後台回傳的儲值金餘額不足
#   JSON（stored_value_balance 存在且 count=0），直接明確告知餘額不足與目前餘額，
#   不再顯示模糊的「count>0 但查無新單」錯誤。
# v8.4
# - 新增 _assign_mixed_cleaners_to_order：配班優先用排班頁現有一般專員，不足再補檸檬人。
# - 新增 convert_order_multi：一張原單A → 多筆新單B1/B2/B3，每筆各建一張折價券。
#   原單A配班走混合邏輯。備註格式：A+B1+B2+B3 合併服務。
# v8.3 - 排班換人必須勾選足夠不同的檸檬人
# v8.2 - 檸檬人補勾依序檸檬人1/2/3
# v8.1 - 儲值金補價差第二段沿用第一段餘額
# v8.0 - 檸檬人清單解析新增 shift 頁掃描備援
# v7.9 - 檸檬人勾班衝突自動跳過
# v7.8 - 儲值金清零邏輯修正
# v7.7 - 儲值金補價差拆兩段
# v7.3 - PERIOD_DISPLAY_INFO / _format_period_display
# ============================================================
# -*- coding: utf-8 -*-
__version__ = "8.66"

import time
import re
import contextvars
import json
from datetime import date, datetime, timedelta

import requests
from bs4 import BeautifulSoup

import orders
from shared import booking_flow
from shared import cleaning_pattern
from orders import (
    login, get_csrf_token, get_member, pick_best_address_info,
    geocode_address, check_contain, calculate_hour, extract_calc_fields,
    fetch_order_meta_by_order_no, extract_order_cards_from_purchase_html,
    _extract_staff_line, send_confirmation_mail, normalize_phone,
    normalize_addr_for_match, display_period_text, first_nonzero,
    find_nested_value, get_region_by_address, HEADERS,
)
from shared.staff_section import (
    get_section_raw, slot_exists_in_section_response,
    extract_cleaners_from_section_response, format_staff_from_cleaners,
)
from shared.text_parsing import (
    PAYWAY_MAP, CLEAN_TYPE_LABELS, PERIOD_DISPLAY_INFO,
    normalize_booking_payway, _read_payway, _format_period_display, _extract_actual_service_time,
    _extract_phone_from_block_lines, _parse_service_date_time_loose, _extract_money_line,
    _extract_total_amount_line, _extract_fare_line, _extract_person_hour_line, _count_staff_from_lines,
    _fix_address_district_order, _extract_district_from_address, _normalize_city_for_country_id,
    _extract_address_line, _date_not_after_today, _extract_label_value,
    _is_target_day, _filter_periods_by_preference, lookup_company_name_by_tax_id, _day_type_from_date,
    _extract_payway_line, _is_paid_order_text, _extract_invoice_line, _extract_clean_type_line,
)
from accounts import ACCOUNTS
from shared.env_config import apply_env

BOOKING_ENDPOINT_MAP = {name: booking_flow.route_for(name).path for name in ("信用卡", "ATM", "儲值金")}



from service_pricing import account_balance, customer_tier, unit_price as service_unit_price, apply_booking_price, load_config, makeup_paid_tier, period_price_mismatch

TAX_RATE = 1.05


from shared.address_resolution import (
    COUNTRY_ID_BY_CITY_AREA, _split_booking_address, _assert_address_region_resolved,
    _area_district_from_info, _complete_missing_district, _validate_area_not_known_bad,
    _validate_address_before_submit,
)

from shared.coupon import (
    COUPON_COMPANY_ID_MAP, COUPON_SERVICE_ITEM_MAP, COUPON_TYPE_MAP, COUPON_ADD_URL_PATH,
    _get_newest_coupon_code, _build_coupon_via_session,
)

from shared.cleaner_shift import (
    VALUE_TO_SHIFT_CODE, SHIFT_CONFLICT_TABLE, PERIOD_TO_SHIFT_CODE,
    _period_to_shift_code, _shift_value_to_code, _shift_value_to_code_by_name,
    _shift_code_to_value, _shift_code_to_group, _shift_codes_conflict,
    _parse_cleaner_shift_page, _get_cleaner_shift_form_info, _get_cleaner_shifts_on_date,
    _search_lemon_cleaners, _set_cleaner_shift_if_available, ensure_lemon_cleaner_shifts,
    _get_schedule_edit_info, lemon_shortfall, count_section_available, release_unused_lemon_shifts,
)

from shared.backend_client import (
    PURCHASE_FILTER_PARAMS_TEMPLATE, _fetch_order_edit_id, PURCHASE_STATUS_PAID,
    get_last_purchase_fetch_debug, _fetch_purchase_blocks_for_phone, list_order_numbers_for_phone,
)


# =========================================================
# 基礎工具函式
# =========================================================







def _build_combined_period_display(orders_data):
    parts = []
    total_ph = 0
    orders_list = list(orders_data)
    for o in sorted(orders_list, key=lambda x: str(x.get("period_s") or "").replace(" ", "")):
        period_raw = str(o.get("period_s") or "").replace(" ", "")
        actual = str(o.get("actual_period") or "").replace(" ", "")
        person_str = str(o.get("person") or "").strip()
        p_str = _format_period_display(period_raw, person_str, display_override=actual)
        parts.append(p_str)
        info = PERIOD_DISPLAY_INFO.get(period_raw)
        if info:
            try:
                h = int(float(info[0].replace("小時", "")))
                p = int(person_str) if person_str else 0
                total_ph += h * p
            except Exception:
                pass
    combined = "＋".join(parts)
    # v8.6：每筆訂單經 _format_period_display 已自帶一次「，共X人時」小計，
    # 只有在合併「多筆」訂單時才需要再附加一次整體加總，否則單筆訂單會重複顯示兩次。
    if total_ph and len(parts) > 1:
        combined += f"，共{total_ph}人時"
    return combined


def _configure_environment(env_name):
    return apply_env(orders, env_name)


def _booking_url_for_payway(base_url, payway):
    return booking_flow.booking_url(base_url, payway)


def _get_booking_token_for_payway(session, base_url, payway):
    orders.BOOKING_URL = _booking_url_for_payway(base_url, payway)
    return get_csrf_token(session)


def _fetch_csrf_from_url(session, url):
    """從指定頁面抓 CSRF token，不影響 orders.BOOKING_URL 等全域設定。
    v8.5：用於儲值金訂單 check_contain 失敗時，向 /booking/single 借一個可靠的 token。"""
    resp = session.get(url, headers=HEADERS, allow_redirects=True)
    if resp.status_code != 200:
        return ""
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', resp.text)
    return m.group(1) if m else ""


def _build_booking_submit_data(base_data, token, payway, slot):
    return booking_flow.build_submit_data(base_data, token, payway, slot)



def _fetch_line_url_for_order_no(session, order_no):
    """
    v2026.07.07 新功能：抓某張訂單卡片裡的 LINE 聊天連結網址。
    extract_order_cards_from_purchase_html 把 HTML 轉成純文字，LINE 連結的
    網址（href）會被丟掉，只留下顯示文字「LINE」，所以這裡改成直接在原始
    HTML 裡找到對應訂單編號所在的那個 <tr>，再從裡面找 chat.line.biz 的連結。
    """
    params = dict(PURCHASE_FILTER_PARAMS_TEMPLATE)
    params["orderNo"] = str(order_no or "").strip()
    resp = session.get(orders.PURCHASE_URL, params=params, headers=HEADERS, allow_redirects=True)
    if resp.status_code != 200:
        return ""
    soup = BeautifulSoup(resp.text, "html.parser")
    target = str(order_no or "").strip()
    for tr in soup.find_all("tr"):
        if target in tr.get_text():
            line_a = tr.find("a", href=re.compile(r"chat\.line\.biz"))
            if line_a:
                return str(line_a.get("href", "")).strip()
    return ""


def _fetch_purchase_block_for_order_no(session, order_no):
    params = dict(PURCHASE_FILTER_PARAMS_TEMPLATE)
    params["orderNo"] = str(order_no or "").strip()
    resp = session.get(orders.PURCHASE_URL, params=params, headers=HEADERS, allow_redirects=True)
    if resp.status_code != 200:
        raise Exception(f"查詢訂單失敗：HTTP {resp.status_code}")
    target = str(order_no or "").strip()
    line_url = ""
    soup = BeautifulSoup(resp.text, "html.parser")
    for tr in soup.find_all("tr"):
        if target in tr.get_text():
            line_a = tr.find("a", href=re.compile(r"chat\.line\.biz"))
            if line_a:
                line_url = str(line_a.get("href", "")).strip()
            break
    for block in extract_order_cards_from_purchase_html(resp.text):
        if block.get("order_no") == target:
            block["line_url"] = line_url
            return block
    raise Exception(f"查無訂單：{target}")


def _staff_name_key(value):
    """把後台班表上的人員顯示文字正規化成可比對的姓名。"""
    text = re.sub(r"\s+", "", str(value or ""))
    lemon = re.search(r"檸檬人\d+", text)
    if lemon:
        return lemon.group(0)
    text = re.sub(r"\(\d+\).*$", "", text)
    return text.strip()


def _period_bounds_minutes(value):
    match = re.search(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})", str(value or ""))
    if not match:
        return None
    start = int(match.group(1)) * 60 + int(match.group(2))
    end = int(match.group(3)) * 60 + int(match.group(4))
    return (start, end) if end > start else None


def _periods_overlap(left, right):
    left_bounds = _period_bounds_minutes(left)
    right_bounds = _period_bounds_minutes(right)
    if not left_bounds or not right_bounds:
        return False
    return max(left_bounds[0], right_bounds[0]) < min(left_bounds[1], right_bounds[1])


def _period_from_schedule_text(value):
    compact = re.sub(r"\s+", "", str(value or ""))
    for period in sorted(PERIOD_TO_SHIFT_CODE, key=len, reverse=True):
        if period in compact:
            return period
    return ""


def _unassigned_label_staff_name(value):
    """解析班表灰底「未配班」區塊內的人員標籤。

    實際文字會帶班別/時數前綴與評分後綴，例如
    ``6檸檬人40`` -> ``檸檬人4``、``48汪才開3`` -> ``汪才開``。
    """
    text = re.sub(r"\s+", "", str(value or "")).strip()
    lemon = re.match(r"^\d*檸檬人(?P<number>\d+|[甲乙丙丁戊己])(?P<rating>\d)$", text)
    if lemon:
        return f"檸檬人{lemon.group('number')}"
    normal = re.match(
        r"^\d+[×xX♀♂]*"
        r"(?P<name>[\u3400-\u9fff·‧]{2,})"
        r"\d*[VDNX]?$",
        text,
    )
    return normal.group("name") if normal else ""


def _parse_schedule_unassigned_staff(html_text, service_date, period_s):
    """從 /schedule 取出指定日期、完整時段的灰底未配班名單。"""
    soup = BeautifulSoup(html_text or "", "html.parser")
    target_period = str(period_s or "").replace(" ", "")
    target_mmdd = str(service_date or "")[5:]
    found_cell = False
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        headers = rows[0].find_all(["th", "td"], recursive=False)
        periods = [_period_from_schedule_text(cell.get_text(" ", strip=True)) for cell in headers]
        if target_period not in periods:
            continue
        for row in rows[1:]:
            cells = row.find_all(["th", "td"], recursive=False)
            if not cells:
                continue
            row_text = row.get_text(" ", strip=True)
            if target_mmdd and target_mmdd not in row_text and str(service_date) not in row_text:
                continue
            for index, cell in enumerate(cells):
                if index < len(periods) and periods[index] == target_period:
                    found_cell = True
                if index >= len(periods) or periods[index] != target_period:
                    continue
                grey_blocks = cell.select('p[style*="616161"], div[style*="616161"]')
                for block in grey_blocks:
                    block_text = block.get_text(" ", strip=True)
                    count_match = re.search(r"未配班\s*(\d+)\s*人", block_text)
                    if not count_match:
                        continue
                    expected_count = int(count_match.group(1))
                    names = set()
                    unparsed = []
                    leaf_spans = [
                        span for span in block.find_all("span")
                        if not span.find("span") and not span.find_parent("a")
                    ]
                    for span in leaf_spans:
                        label = span.get_text(" ", strip=True)
                        name = _unassigned_label_staff_name(label)
                        if name:
                            names.add(_staff_name_key(name))
                        elif label and not re.search(r"未配班", label):
                            unparsed.append(label)
                    # v8.75：span 結構不同時（例如名字包在 <a> 或 <br> 分隔），改用區塊文字逐詞補解析。
                    if len(names) < expected_count:
                        tail = block_text[count_match.end():]
                        for token in re.split(r"[\s,，、]+", tail):
                            name = _unassigned_label_staff_name(token)
                            if name:
                                names.add(_staff_name_key(name))
                            elif token and token not in unparsed:
                                unparsed.append(token)
                    return {"count": expected_count, "names": names, "raw_text": block_text,
                            "unparsed": unparsed}
    # v8.72：找得到該日該時段的格子、只是沒有灰底區塊＝這個時段沒有人未配班（0 人），
    # 不是讀取失敗。舊版回傳 None，讓訂單轉換第一段在空白時段直接停止、不去補檸檬人。
    if found_cell:
        return {"count": 0, "names": set(), "raw_text": ""}
    return None


def _get_unassigned_staff_for_period(session, base_url, service_date, period_s):
    """即時讀取班表灰底未配班名單；不完整時失敗關閉。"""
    resp = session.get(
        f"{base_url}/schedule",
        params={"date": str(service_date), "staffId": ""},
        headers=HEADERS,
        allow_redirects=True,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"未配班名單查詢失敗（HTTP {resp.status_code}）")
    html = resp.text or ""
    if "login" in str(getattr(resp, "url", "")).lower() or re.search(
        r'type=["\']password["\']', html, re.I,
    ):
        raise RuntimeError("後台登入已失效，無法讀取未配班名單")
    parsed = _parse_schedule_unassigned_staff(html, service_date, period_s)
    if parsed is None:
        raise RuntimeError(f"班表找不到 {service_date} {period_s} 的未配班區塊")
    expected_count = int(parsed.get("count") or 0)
    names = set(parsed.get("names") or set())
    # v8.75：名單是「可以用的人」白名單，少解析到幾位只會讓可用的人變少（不足時會補勾
    # 檸檬人），不會動到別人的專員，所以不再整個停止；改成記下警告讓畫面顯示。
    # 解析到的人數比畫面多才代表解析錯誤，仍停止。
    if len(names) > expected_count:
        raise RuntimeError(
            f"未配班名單解析異常：畫面顯示 {expected_count} 人，卻解析到 {len(names)} 人"
        )
    if len(names) < expected_count:
        missing = "、".join(parsed.get("unparsed") or []) or "（無法辨識）"
        parsed["warning"] = (
            f"未配班顯示 {expected_count} 人，只辨識到 {len(names)} 人"
            f"（未辨識：{missing}），未辨識的人不會被使用"
        )
        try:
            import streamlit as _st
            _st.caption(f"ℹ️ {service_date} {period_s}：{parsed['warning']}")
        except Exception:
            pass
    return parsed


def _get_occupied_staff_for_period(
    session, base_url, service_date, period_s, exclude_purchase_id=None,
):
    """找出同日、服務時間重疊且已綁在其他訂單的人員。

    /schedule/edit 會把別張訂單的 shiftId 列成候選，因此不能只相信
    修改頁。查詢無法驗證時拋錯，由呼叫端停止任何寫入。
    """
    occupied = set()
    exclude_purchase_id = str(exclude_purchase_id or "").strip()
    saw_excluded_purchase = False
    for page in range(1, 81):
        params = dict(PURCHASE_FILTER_PARAMS_TEMPLATE)
        params.update({
            "clean_date_s": str(service_date),
            "clean_date_e": str(service_date),
            "page": str(page),
        })
        resp = session.get(
            f"{base_url}/purchase", params=params,
            headers=HEADERS, allow_redirects=True,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"占用人力查詢失敗（HTTP {resp.status_code}）")
        html = resp.text or ""
        if "login" in str(getattr(resp, "url", "")).lower() or (
            re.search(r'type=["\']password["\']', html, re.I)
            and not re.search(r'/schedule/edit\?', html, re.I)
        ):
            raise RuntimeError("後台登入已失效，無法確認人力是否未安排")
        soup = BeautifulSoup(html, "html.parser")
        rows = []
        order_row_count = 0
        target_re = re.compile(rf"\b(?:LC|TT)0*{re.escape(exclude_purchase_id)}\b") if exclude_purchase_id else None
        for tr in soup.find_all("tr"):
            tr_text = tr.get_text(" ", strip=True)
            if re.search(r"\b(?:LC|TT)\d+\b", tr_text):
                order_row_count += 1
            # 目標訂單只要出現在當日清單就算找到；改日期後原單常常還沒有專員
            # （沒有 /schedule/edit 連結），之前因此誤判「找不到目標訂單」。
            if target_re and target_re.search(tr_text):
                saw_excluded_purchase = True
            shift_links = tr.find_all("a", href=re.compile(r"/schedule/edit\?", re.I))
            if shift_links:
                rows.append((tr, shift_links))
        for tr, shift_links in rows:
            row_text = tr.get_text(" ", strip=True)
            row_date, row_period = _parse_service_date_time_loose(row_text)
            if row_date != str(service_date) or not _periods_overlap(row_period, period_s):
                continue
            purchase_ids = set()
            for link in shift_links:
                match = re.search(r"(?:[?&])purchase_id=(\d+)", str(link.get("href", "")))
                if match:
                    purchase_ids.add(match.group(1))
            if exclude_purchase_id and exclude_purchase_id in purchase_ids:
                saw_excluded_purchase = True
                continue
            for link in shift_links:
                name = _staff_name_key(link.get_text(" ", strip=True))
                if name:
                    occupied.add(name)
        if order_row_count < 20:
            break
    if exclude_purchase_id and not saw_excluded_purchase:
        raise RuntimeError(
            f"{service_date} 的訂單清單找不到目標訂單 ID {exclude_purchase_id}"
            "（原訂單日期可能沒改成功），無法安全換班"
        )
    return occupied


def _assert_booking_staff_unassigned(
    session, base_url, service_date, period_s, cleaners, needed_people=None,
):
    """成單前防線：只接受班表灰底「未配班」人力。"""
    unassigned = _get_unassigned_staff_for_period(
        session, base_url, service_date, period_s,
    )
    allowed = set(unassigned.get("names") or set())
    needed = int(needed_people or len(cleaners or []) or 0)
    if int(unassigned.get("count") or 0) < needed:
        raise Exception(
            f"已停止成立訂單：{service_date} {period_s} "
            f"未配班只剩 {unassigned.get('count', 0)} 人，需要 {needed} 人。"
        )
    selected = {_staff_name_key(name) for name in (cleaners or []) if _staff_name_key(name)}
    outside_allowlist = sorted(selected - allowed)
    if outside_allowlist:
        raise Exception(
            "已停止成立訂單：後台班表 API 回傳的人員不在灰底「未配班」名單（"
            + "、".join(outside_allowlist)
            + "）。"
        )

    # 保留訂單列表重疊檢查作為第二道防線。
    occupied = _get_occupied_staff_for_period(session, base_url, service_date, period_s)
    conflicts = sorted(selected & occupied)
    if conflicts:
        raise Exception(
            "已停止成立訂單：後台班表回傳的人力已被其他重疊訂單安排（"
            + "、".join(conflicts)
            + "）。系統不會動用其他訂單的人力，請改用未安排人力。"
        )


def _check_order_no_duplicate(session, order_no):
    """
    v8.13：檢查這個訂單編號在後台訂單列表用「訂單編號」篩選查詢時，
    是否對應到一張以上的訂單卡片——這是後台偶發「產生重複訂單編號」問題的偵測方式。
    正常情況下同一個訂單編號應該只會對應到一張訂單卡片。
    回傳 (is_duplicate: bool, count: int)；查詢失敗時回傳 (False, 1)，不擋建單流程。
    """
    try:
        params = dict(PURCHASE_FILTER_PARAMS_TEMPLATE)
        params["orderNo"] = str(order_no or "").strip()
        resp = session.get(orders.PURCHASE_URL, params=params, headers=HEADERS, allow_redirects=True)
        if resp.status_code != 200:
            return False, 1
        target = str(order_no or "").strip()
        matched_blocks = [b for b in extract_order_cards_from_purchase_html(resp.text) if b.get("order_no") == target]
        count = len(matched_blocks)
        return count > 1, max(count, 1)
    except Exception:
        return False, 1
























def _extract_service_type_label(lines):
    """
    v2026.07.06：從訂單卡片的文字行裡抓實際服務類型（居家清潔／辦公室清潔／
    裝修細清／大掃除／搬出清潔／搬入清潔），用於「用訂單編號查詢/重新產生
    LINE通知」這個路徑——之前這裡完全沒有抓服務類型，導致 build_line_message
    永遠拿不到 clean_type_id，訊息一律顯示「居家清潔」，不管實際訂的是什麼
    服務。訂單列表卡片上服務類型是獨立一行文字（例如圖片裡的橘字「辦公室
    清潔」），直接逐行比對已知類別名稱即可。
    """
    known_labels = ["居家清潔", "辦公室清潔", "裝修細清", "大掃除", "搬出清潔", "搬入清潔"]
    for line in lines:
        text = str(line).strip()
        if text in known_labels:
            return text
    return ""


def _service_amount_from_block(joined_text, fare):
    total = _extract_total_amount_line(joined_text)
    if not total:
        return ""
    try:
        total_num = int(round(float(str(total).replace(",", ""))))
        fare_num = int(round(float(str(fare or "0").replace(",", ""))))
        # 車馬費等於總金額時（服務本身已被折抵完畢，只剩車馬費）也要視為
        # 服務金額歸零，不能因為 total_num > fare_num 用嚴格大於就漏掉相等
        # 的情況（原本會錯誤回傳整筆 total_num，導致該自動標記已付款／不
        # 開立發票的訂單被誤判成「服務金額未歸零」而卡住）。
        amount = max(0, total_num - fare_num) if fare_num else total_num
        return str(amount)
    except Exception:
        return total




# =========================================================
# 會員查詢 & 訂單建立
# =========================================================

from shared.member_lookup import (
    get_customer_paid_orders, _match_person_hour, _order_person_hour,
    get_last_paid_per_address, get_last_paid_summary, get_unserved_paid_orders,
)


def quick_lookup_member(env_name, backend_email, backend_password, phone, clean_type_id="1"):
    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗，請確認帳號密碼")
    token = get_csrf_token(session)
    phone = normalize_phone(phone)
    member_payload = get_member(session, phone, token, clean_type_id)
    return {"session": session, "token": token, "phone": phone, "member_payload": member_payload, "base_url": base_url, "env_name": env_name}




def quick_check_available_slots(env_name, payway, lookup_result, address, clean_type_id, date_s, hour, person="2", periods=None, period_hours=None):
    base_url = _configure_environment(env_name)
    session = lookup_result["session"]
    token = _get_booking_token_for_payway(session, base_url, payway)
    member_payload = lookup_result["member_payload"]
    if not member_payload:
        raise Exception("此電話查無會員資料，請先查詢會員")
    member = member_payload.get("member", {})
    best_addr, address_parts, addr_check = resolve_backend_booking_address(
        session, member_payload, address, token, clean_type_id,
        phone=lookup_result.get("phone", ""),
    )
    selected_address_for_lookup = str(address).strip()
    selected_address_for_submit = str(best_addr.get("address") or address).strip()
    old_purchase = best_addr.get("purchase", {}) if isinstance(best_addr.get("purchase"), dict) else {}

    def pick(key, default=""):
        value = old_purchase.get(key)
        return value if value not in (None, "") else default

    base_data = {
        "clean_type_id": clean_type_id, "phone": lookup_result.get("phone", ""),
        "name": str(member.get("name") or "").strip(), "email": str(member.get("email") or "").strip(),
        "tel": str(member.get("tel") or lookup_result.get("phone", "")),
        "line": str(member.get("line") or ""), "fbName": str(member.get("fb_name") or ""),
        "fb": str(member.get("fb") or ""), "memoProcess": str(member.get("memo_process") or ""),
        "memoFinance": str(member.get("memo_finance") or ""),
        "addressId": str(best_addr.get("addressId") or ""),
        "country_id": str(address_parts.get("country_id") or best_addr.get("country_id") or pick("country_id", "")),
        "address": selected_address_for_submit, "ping": str(pick("ping", "4")),
        "room": str(pick("room", "0")), "bathroom": str(pick("bathroom", "0")),
        "balcony": str(pick("balcony", "0")), "livingroom": str(pick("livingroom", "0")),
        "kitchen": str(pick("kitchen", "0")), "window": str(pick("window", "")),
        "shutter": str(pick("shutter", "")), "clothes": str(pick("clothes", "0")),
        "dyson": str(pick("dyson", "0")), "refrigerator": str(pick("refrigerator", "0")),
        "disinfection": str(pick("disinfection", "0")), "go_abord": str(pick("go_abord", "0")),
        "home_move": str(pick("home_move", "0")), "storage": str(pick("storage", "0")),
        "cabinet": str(pick("cabinet", "0")), "quintuple": str(pick("quintuple", "0")),
        # 辦公室清潔細項（辦公室／會議室／廁所／茶水間／座位），沿用上一筆同地址訂單。
        "office": str(pick("office", "0")), "meetingroom": str(pick("meetingroom", "0")),
        "toilet": str(pick("toilet", "0")), "tearoom": str(pick("tearoom", "0")),
        "seat": str(pick("seat", "0")),
        **({"uncleaned": "1"} if str(pick("uncleaned", "0")) == "1" else {}),
        **({"pet": "1"} if str(pick("pet", "0")) == "1" else {}),
        "hour": str(int(float(hour))), "price": "", "price_vvip": "",
        "person": str(person), "date_s": date_s, "period_s": "", "period": "",
        "cycle": "1", "fare": "", "memo": "",
        "notice": str(best_addr.get("notice") or old_purchase.get("notice") or ""),
        "discount_code": "", "payway": PAYWAY_MAP.get(payway, "2"),
        "invoice_type": "2", "carrier_type_id": "1",
        "carrier_info": str(member.get("email") or ""),
        "company_title": "", "company_no": "", "donate_code": "8585", "is_backend": "477",
        "member_id": str(member.get("member_id") or ""),
        "company_id": str(best_addr.get("company_id") or best_addr.get("companyId") or pick("company_id", "")),
        "area_id": str(best_addr.get("area_id") or best_addr.get("areaId") or pick("area_id", "")),
        "lat": str(best_addr.get("lat") or pick("lat", "")),
        "lng": str(best_addr.get("lng") or pick("lng", "")),
    }
    rows = []
    for period in periods or []:
        slot = f"{date_s}_{period}"
        data = base_data.copy()
        data["period_s"] = period
        data["hour"] = str(int(float((period_hours or {}).get(period, hour))))
        calc_result = calculate_hour(session, data, token)
        if not calc_result:
            rows.append({"date": date_s, "period": period, "available": False, "staff": "", "error": "計算時數失敗"})
            continue
        calc_fields = extract_calc_fields(calc_result, fallback_hours=data["hour"], fallback_fare="0")
        data["price"] = str(calc_fields.get("price") or "0")
        data["price_vvip"] = str(calc_fields.get("price_vvip") or "0")
        data["fare"] = str(calc_fields.get("fare") or "0")
        raw_section = get_section_raw(session, data, token, slot)
        available = slot_exists_in_section_response(raw_section, slot)
        cleaners = extract_cleaners_from_section_response(raw_section, slot) if available else []
        rows.append({"date": date_s, "period": period, "available": available, "staff": format_staff_from_cleaners(cleaners, people=person) if available else ""})
    return rows


def _sections_on_date(raw, service_date):
    """列出後台查詢班表回覆中，指定日期的所有時段（只讀取，不做判斷）。"""
    try:
        data = json.loads(str(raw or ""))
    except Exception:
        return ""
    if isinstance(data, dict):
        data = data.get("data") or data.get("result") or data.get("sections") or []
    sections = []
    for item in (data if isinstance(data, list) else []):
        if not isinstance(item, dict) or str(item.get("date") or "").strip() != str(service_date):
            continue
        section = str(item.get("section") or "").strip()
        cleaners = item.get("cleaner") or []
        names = "、".join(str(x) for x in cleaners) if isinstance(cleaners, list) else str(cleaners)
        if section:
            sections.append(f"{section}（{names}）" if names else section)
    return "；".join(sections)


_LEMON_TRACKER = contextvars.ContextVar("lemon_tracker", default=None)


def _release_tracked_lemons(tracker, order_failed):
    msgs = []
    for item in tracker or []:
        try:
            res = release_unused_lemon_shifts(item["session"], item["base_url"], item["date"], item["period"],
                                              item["added"], order_failed=order_failed)
            if res.get("message"):
                msgs.append(res["message"])
        except Exception as exc:
            msgs.append(f"⚠️ 取消未用檸檬人勾班失敗：{exc}")
    return "；".join(msgs)


FALLBACK_BOOKING_ADDRESS = "台北市大安區信義路四段210號4樓"
_BOOKING_ADDRESS_INFO = contextvars.ContextVar("booking_address_info", default=None)


class OutOfServiceAreaError(Exception):
    """補勾檸檬人成功後重查仍沒有時段：視為此地址不在服務區域。"""


_QUICK_CREATE_PARAMS = (
    "env_name", "payway", "region", "lookup_result", "address", "clean_type_id",
    "date_s", "period_s", "hour",
)


def _run_with_lemon_release(args, kwargs, addr_holder=None):
    tracker = []
    reset = _LEMON_TRACKER.set(tracker)
    reset_addr = _BOOKING_ADDRESS_INFO.set(addr_holder)
    try:
        result = _quick_create_order_impl(*args, **kwargs)
    except Exception as exc:
        _LEMON_TRACKER.reset(reset)
        _BOOKING_ADDRESS_INFO.reset(reset_addr)
        note = _release_tracked_lemons(tracker, order_failed=True)
        if note:
            wrapped = (OutOfServiceAreaError if isinstance(exc, OutOfServiceAreaError) else Exception)(f"{exc}（{note}）")
            raise wrapped from exc
        raise
    _LEMON_TRACKER.reset(reset)
    _BOOKING_ADDRESS_INFO.reset(reset_addr)
    note = _release_tracked_lemons(tracker, order_failed=False)
    if note:
        if isinstance(result, dict):
            result["lemon_release"] = note
        try:
            import streamlit as _st
            (_st.warning if "⚠️" in note else _st.info)(f"🍋 訂單 {(result or {}).get('order_no', '')}：{note}")
        except Exception:
            pass
    return result


def _update_order_address(session, base_url, order_no, info):
    """v8.70：訂單修改頁把地址改回客人真正地址（地址、服務區域、經緯度）。"""
    edit_id = _fetch_order_edit_id(session, order_no)
    if not edit_id:
        return False, f"找不到訂單 {order_no} 的編輯 ID"
    edit_url = f"{base_url}/purchase/edit/{edit_id}"
    get_resp = session.get(edit_url, headers=HEADERS, allow_redirects=True)
    if get_resp.status_code != 200:
        return False, f"無法開啟編輯頁面：HTTP {get_resp.status_code}"
    token_m = re.search(r'<meta name="csrf-token" content="([^"]+)"', get_resp.text) or re.search(r'name="_token"[^>]*value="([^"]+)"', get_resp.text)
    csrf = token_m.group(1) if token_m else ""
    if not csrf:
        return False, "無法取得 CSRF token"
    overrides = {"address": info.get("address", "")}
    for key in ("area_id", "lat", "lng"):
        if info.get(key):
            overrides[key] = info[key]
    payload = _build_purchase_edit_payload_from_page(get_resp.text, csrf, overrides=overrides)
    if info.get("country_id") and "country_id" in payload:
        payload["country_id"] = info["country_id"]
    post_resp = session.post(edit_url, data=payload,
                             headers={**HEADERS, "Content-Type": "application/x-www-form-urlencoded"}, allow_redirects=True)
    if post_resp.status_code not in (200, 302):
        return False, f"HTTP {post_resp.status_code}"
    check = session.get(edit_url, headers=HEADERS, allow_redirects=True)
    now_addr = str((_extract_purchase_json_from_edit_html(check.text) or {}).get("address") or "")
    if normalize_addr_for_match(now_addr) != normalize_addr_for_match(info.get("address", "")):
        return False, f"送出後訂單地址仍為「{now_addr}」"
    return True, ""


def quick_create_order(*args, **kwargs):
    """v8.68：包住實際成單；本次補勾的檸檬人成單後沒用到（或訂單失敗）就取消勾班。

    v8.71：不再改用 FALLBACK_BOOKING_ADDRESS 代約。補勾檸檬人後仍查不到時段就直接失敗，
    不送出任何訂單（補勾的檸檬人照常取消）。
    """
    return _run_with_lemon_release(args, kwargs, {})

def _quick_create_order_impl(
    env_name, payway, region, lookup_result, address, clean_type_id,
    date_s, period_s, hour, person="2", fallback_fare="0", discount_code="",
    payment_type="", carrier_info="", company_no="", company_title="",
    invoice_type_override="", carrier_type_id_override="", donate_code_override="",
    extra_fields=None, allow_auto_lemon_shift=False, pricing_balance=None,
    pricing_tier=None,
):
    _ctx = _prepare_booking_data(
        env_name, payway, lookup_result, address, clean_type_id, date_s, period_s, hour,
        person=person, fallback_fare=fallback_fare, discount_code=discount_code,
        payment_type=payment_type, carrier_info=carrier_info, company_no=company_no,
        company_title=company_title, invoice_type_override=invoice_type_override,
        carrier_type_id_override=carrier_type_id_override,
        donate_code_override=donate_code_override, extra_fields=extra_fields,
        pricing_balance=pricing_balance, pricing_tier=pricing_tier,
    )
    payway, base_url, session, token = _ctx["payway"], _ctx["base_url"], _ctx["session"], _ctx["token"]
    base_data, phone, member_name = _ctx["base_data"], _ctx["phone"], _ctx["member_name"]
    selected_address = _ctx["selected_address"]
    _addr_holder = _BOOKING_ADDRESS_INFO.get()
    if isinstance(_addr_holder, dict):
        _addr_holder.update({k: str(base_data.get(k) or "") for k in ("address", "area_id", "lat", "lng", "country_id", "fare")})
    slot = f"{date_s}_{period_s}"
    raw_section, token, auto_shift_result = _query_booking_slot_with_lemon_retry(
        session, base_url, payway, base_data, token, slot, allow_auto_lemon_shift,
    )
    # 與批次成單一致：以後台班表回傳的可勾選時段為準，不另外比對未配班名單。
    cleaners = extract_cleaners_from_section_response(raw_section, slot)
    if callable(discount_code):
        # 步驟 10：查到班表時段後才產生優惠代碼（例如訂單轉換的折價券）。
        base_data["discount_code"] = str(discount_code() or "")
    # 正式送出前一律向這筆訂單實際使用的建單網址取得最新 token。
    booking_url = _booking_url_for_payway(base_url, payway)
    _fresh_token = _fetch_csrf_from_url(session, booking_url)
    if _fresh_token:
        token = _fresh_token
    staff_display = format_staff_from_cleaners(cleaners, people=person)
    def _blocks_on_service_date():
        # 第一頁依服務日期排序只有 20 筆；再依本次服務日期翻頁查，避免新單在後面頁數找不到。
        merged = {b.get("order_no"): b for b in _fetch_purchase_blocks_for_phone(session, phone, name=member_name) if b.get("order_no")}
        for b in _order_blocks_for_dates(session, phone, [date_s]):
            merged.setdefault(b["order_no"], b)
        return list(merged.values())

    before_order_nos = {b["order_no"] for b in _blocks_on_service_date()} | set(list_order_numbers_for_phone(session, phone, name=member_name))
    booking_resp = session.post(booking_url, data=_build_booking_submit_data(base_data, token, payway, slot), headers=HEADERS, allow_redirects=True)
    display_period = display_period_text(period_s.split("-")[0], period_s.split("-")[1])
    after_order_nos = set()
    new_order_nos = set()
    for wait_seconds in (1, 2, 3, 5):
        time.sleep(wait_seconds)
        after_order_nos = list_order_numbers_for_phone(session, phone, name=member_name)
        new_order_nos = after_order_nos - before_order_nos
        if new_order_nos:
            break

    def _find_matching_order_after_submit():
        blocks = _blocks_on_service_date()
        target_addr_norm = normalize_addr_for_match(selected_address)
        target_period_compact = str(period_s or "").replace(" ", "")
        target_display_compact = str(display_period or "").replace(" ", "")
        matched = []
        for block in blocks:
            order_no_candidate = block.get("order_no")
            if not order_no_candidate:
                continue
            lines = block.get("lines", [])
            joined = "\n".join(lines)
            service_date_found, service_time_found = _parse_service_date_time_loose(joined)
            if service_date_found != date_s:
                continue
            joined_addr_norm = normalize_addr_for_match(joined)
            if target_addr_norm and target_addr_norm not in joined_addr_norm:
                continue
            payway_found = _extract_payway_line(joined)
            if payway_found and payway_found != payway:
                continue
            time_compact = str(service_time_found or "").replace(" ", "")
            if target_period_compact and target_period_compact not in time_compact and target_display_compact not in time_compact:
                continue
            matched.append(order_no_candidate)
        new_matches = set(matched) - before_order_nos
        return next(iter(new_matches)) if len(new_matches) == 1 else None

    # 一律比對本次新單的地址、日期、時段及付款方式；不拿舊單或任意候選兜底。
    order_no = _find_matching_order_after_submit()
    if not order_no:
        if payway == "儲值金":
            failed_count = booking_flow.stored_value_failed_count(booking_resp)
            if failed_count > 0:
                raise Exception(f"後台回覆儲值金／購物金餘額不足，有 {failed_count} 筆無法成立訂單。")
        raise Exception("送單結果待確認：尚未找到唯一符合本次資料的新訂單。請先查後台訂單，避免重複送單。")
    meta = fetch_order_meta_by_order_no(session, order_no)
    price_no_tax = base_data["price"]
    confirmed_block = _fetch_purchase_block_for_order_no(session, order_no)
    confirmed_text = "\n".join(confirmed_block.get("lines", []))
    backend_total = _extract_total_amount_line(confirmed_text)
    backend_fare = _extract_fare_line(confirmed_text)
    base_data["fare"] = backend_fare if backend_fare not in (None, "") else base_data["fare"]
    order_total = int(float(backend_total)) if backend_total not in (None, "") else ""
    price_with_tax = max(order_total - int(float(base_data["fare"] or 0)), 0) if order_total != "" else ""
    # v8.13：建單成功後檢查此訂單編號是否重複對應到多張訂單卡片
    _is_dup, _dup_count = _check_order_no_duplicate(session, order_no)
    _dup_warning = (
        f"⚠️ 訂單編號重複警示：訂單編號 {order_no} 目前查詢到 {_dup_count} 張不同的訂單卡片，"
        f"這是後台偶發的訂單編號重複問題，請務必至後台人工確認，避免訂單資料互相搞混或覆蓋！"
        if _is_dup else ""
    )
    # v2026.07.06：跟「新客資料拆解」流程（quick_create_new_customer_order）
    # 補齊同一個「地址比對警示」——後台在存地址時有時會自動加上不正確的市/區
    # 前綴（例如把地址誤判成大安區），這是後台端自己的地址正規化行為，不是本
    # 系統送出的地址資料有誤。之前這個檢查只有新客流程有，舊客快速建單完全
    # 沒有，導致舊客訂單出現同樣的地址跑掉狀況時，畫面上完全看不出來。
    address_mismatch_warning = ""
    backend_actual_address = ""
    try:
        _verify_block = _fetch_purchase_block_for_order_no(session, order_no)
        _verify_addr = _extract_address_line(_verify_block.get("lines", []))
        if _verify_addr:
            backend_actual_address = _verify_addr
            _norm_submitted = normalize_addr_for_match(selected_address)
            _norm_backend = normalize_addr_for_match(_verify_addr)
            if _norm_submitted and _norm_backend and _norm_submitted != _norm_backend:
                address_mismatch_warning = (
                    f"⚠️ 後台實際地址為「{_verify_addr}」，與送出的「{selected_address}」不同"
                    f"（很可能是後台自動判斷區域時加了不正確的市/區前綴，屬於後台端行為，"
                    f"非本系統送出的資料有誤），請至後台手動確認/修正訂單 {order_no} 的地址。"
                )
    except Exception:
        pass
    calendar_info = orders.sync_proxy_reserve_calendar_from_notice(
        region, date_s, base_data.get("notice", ""),
    )
    return {
        "order_no": order_no, "address": selected_address, "date": date_s,
        "period": display_period, "period_s": period_s, "person": str(person),
        "price": price_no_tax, "price_with_tax": price_with_tax, "service_amount": price_with_tax,
        "order_total": order_total, "discount_code": base_data.get("discount_code", ""),
        "fare": base_data["fare"], "payway": payway, "region": region,
        "clean_type_id": str(clean_type_id),
        "staff": meta.get("服務人員") or staff_display, "service_status": meta.get("服務狀態", "未處理"),
        "order_no_duplicated": _is_dup, "order_no_duplicate_count": _dup_count,
        "duplicate_order_warning": _dup_warning,
        "backend_actual_address": backend_actual_address,
        "address_mismatch_warning": address_mismatch_warning,
        "proxy_calendar": calendar_info,
        "env_name": env_name, "session": session,
    }


def _coupon_title(member_or_payload, order_no="", fallback="", amount=""):
    """優惠券標題＝訂購人姓名＋金額（例：劉子菊9000）；查無姓名時用原訂單／手機末4碼－金額。"""
    data = member_or_payload or {}
    member = data.get("member", data) if isinstance(data, dict) else {}
    name = str((member or {}).get("name") or "").strip()
    amount_text = str(amount if amount not in (None, "") else "").strip()
    if name:
        return f"{name}{amount_text}"
    tail = str(order_no or fallback or "").strip()[-4:]
    return f"{tail}-{amount_text}" if amount_text else tail


_COUPON_REGION_PREFIX = {"台北": "tpe", "台中": "tai"}


def _coupon_prefix(region, fallback):
    """折價券編碼前綴：台北 tpe＋MMDD、台中 tai＋MMDD（MMDD＝訂購日，台灣時間）；其他地區沿用 fallback。"""
    head = _COUPON_REGION_PREFIX.get(str(region or "").strip())
    if not head:
        return fallback
    from zoneinfo import ZoneInfo
    return head + datetime.now(ZoneInfo("Asia/Taipei")).strftime("%m%d")


# =========================================================
# 優惠券 & 訂單備註工具
# =========================================================


def create_coupon(
    env_name, backend_email, backend_password, title, discount,
    date_s, date_e, prefix, piece="1", regions=None, service_items=None,
    coupon_type="不得與其他優惠券重複",
):
    """獨立登入版本的優惠券建立，供 UI 直接呼叫。"""
    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗，請確認帳號密碼")
    regions = regions or ["台北"]
    service_items = service_items or ["居家清潔"]
    coupon_add_url = f"{base_url}{COUPON_ADD_URL_PATH}"
    get_resp = session.get(coupon_add_url, headers=HEADERS, allow_redirects=True)
    if get_resp.status_code != 200:
        raise Exception(f"無法開啟優惠券新增頁面：HTTP {get_resp.status_code}")
    token = ""
    token_match = re.search(r'<meta name="csrf-token" content="([^"]+)"', get_resp.text)
    if token_match:
        token = token_match.group(1)
    if not token:
        token_match2 = re.search(r'name=\"_token\"\s+value=\"([^\"]+)\"', get_resp.text)
        if token_match2:
            token = token_match2.group(1)
    if not token:
        raise Exception("無法取得 CSRF token，請確認已登入後台")
    fields = [
        ("coupon_type_id", COUPON_TYPE_MAP.get(coupon_type, "1")),
        ("title", str(title).strip()), ("date_s", str(date_s).strip()),
        ("date_e", str(date_e).strip()), ("prefix", str(prefix).strip()),
        ("discount", str(int(float(discount)))), ("piece", str(int(piece))), ("_token", token),
    ]
    for r in (regions or ["台北"]):
        fields.append(("company_id[]", COUPON_COMPANY_ID_MAP.get(r, "1")))
    for s in (service_items or ["居家清潔"]):
        fields.append(("service_item[]", COUPON_SERVICE_ITEM_MAP.get(s, "1")))
    coupon_files3 = [(k, (None, v)) for k, v in fields]
    post_headers3 = {k: v for k, v in HEADERS.items() if k.lower() != "content-type"}
    post_resp = session.post(coupon_add_url, files=coupon_files3, headers=post_headers3, allow_redirects=True)
    if post_resp.status_code not in (200, 302):
        snippet = post_resp.text[:200].replace("\n", " ")
        raise Exception(f"優惠券建立失敗：HTTP {post_resp.status_code}｜{snippet}")
    if post_resp.url and "add" in post_resp.url:
        raise Exception("優惠券建立失敗：後台驗證未通過，請確認區域/服務項目欄位")
    coupon_code = _get_newest_coupon_code(session, base_url, str(prefix).strip())
    return {"success": True, "coupon_prefix": prefix, "coupon_code": coupon_code, "discount": int(float(discount)), "piece": int(piece), "message": f"優惠券建立成功，優惠碼：{coupon_code}"}


def _mark_order_as_paid(session, base_url, order_no):
    """
    v2026.07.10：呼叫後台 /purchase/set_success/{purchase_id}，把訂單標記為
    已付款。用於儲值金補價差第二段（客付補價差單）：這張單本質上是用優惠券
    折抵掉原儲值金餘額金額，客人不需要再實際刷卡/匯款，所以要主動標記為
    已付款，不能讓它卡在待付款狀態。
    """
    edit_id = _fetch_order_edit_id(session, order_no)
    if not edit_id:
        return False, f"無法取得訂單 {order_no} 的後台 ID，無法標記已付款"
    try:
        resp = session.get(f"{base_url}/purchase/set_success/{edit_id}", headers=HEADERS, allow_redirects=True)
        if resp.status_code == 200:
            return True, "已標記為已付款"
        return False, f"標記已付款失敗，HTTP {resp.status_code}"
    except Exception as e:
        return False, f"標記已付款失敗：{e}"


def settle_zero_due_order(session, base_url, order_no):
    """
    訂單轉換／儲值金補價差：新單「總金額扣車馬費」為 0 時，發票欄填「不開立發票」並標記已付款。
    先改發票欄再標記已付款（避免修改頁送出蓋回付款狀態），最後回查訂單卡片確認兩者都生效。
    回傳 (service_due, mark_paid_ok, mark_paid_msg, invoice_note_ok, invoice_note_msg)；
    金額不為 0 時 mark_paid_ok 為 None。
    """
    service_due = _service_due_after_fare(session, order_no)
    if service_due != 0:
        return (service_due, None, f"服務金額未歸零（總金額扣車馬費={service_due}），不自動標記已付款",
                False, "服務金額未歸零，不自動標註不開立發票")
    invoice_ok, invoice_msg = _update_order_invoice_no_text(session, base_url, order_no, "不開立發票")
    paid_ok, paid_msg = _mark_order_as_paid(session, base_url, order_no)
    try:
        joined = "\n".join(_fetch_purchase_block_for_order_no(session, order_no).get("lines", []))
    except Exception as exc:
        joined = ""
        paid_msg = f"{paid_msg}（回查失敗：{exc}）"
    if joined:
        if not re.search(r"付款狀態\s*[：:]\s*已付款", joined):
            paid_ok, paid_msg = False, "已送出，但回查付款狀態不是已付款，請至後台手動標記"
        if "不開立發票" not in joined:
            invoice_ok, invoice_msg = False, "已送出，但回查發票欄沒有「不開立發票」，請至後台手動填寫"
    return service_due, paid_ok, paid_msg, invoice_ok, invoice_msg


def _service_due_after_fare(session, order_no):
    block = _fetch_purchase_block_for_order_no(session, order_no)
    joined = "\n".join(block.get("lines", []))
    fare = _extract_fare_line(joined) or "0"
    service_amount = _service_amount_from_block(joined, fare)
    try:
        return int(float(str(service_amount or "0").replace(",", "")))
    except Exception:
        return None


def _extract_purchase_json_from_edit_html(html_text):
    """
    從訂單修改頁 Vue data() 裡的 purchase JSON 取出真實目前值。
    訂單修改頁有些欄位是 Vue 動態渲染，靜態 HTML 會看到樣板字串或未 checked
    的 radio；更新發票號碼時必須優先用這份 purchase JSON，避免誤改其他欄位。
    """
    marker = "purchase:"
    idx = str(html_text or "").find(marker)
    if idx < 0:
        return {}
    start = idx + len(marker)
    while start < len(html_text) and html_text[start].isspace():
        start += 1
    if start >= len(html_text) or html_text[start] != "{":
        return {}
    decoder = json.JSONDecoder()
    try:
        obj, _end = decoder.raw_decode(html_text[start:])
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _build_purchase_edit_payload_from_page(html_text, csrf, overrides=None):
    """
    組訂單修改頁 POST payload。
    只覆蓋 overrides 指定欄位，其餘欄位用頁面內 Vue purchase JSON 的真實值保留。
    """
    overrides = overrides or {}
    soup = BeautifulSoup(html_text or "", "html.parser")
    existing = {}

    # 先用靜態表單建立基本 payload
    for tag in soup.find_all(["input", "textarea", "select"]):
        name = tag.get("name")
        if not name:
            continue
        if name == "_method":
            continue

        if tag.name == "textarea":
            value = tag.text or ""
        elif tag.name == "select":
            selected = tag.find("option", selected=True)
            value = selected.get("value", "") if selected else ""
        elif tag.get("type") in ("radio", "checkbox"):
            if tag.has_attr("checked"):
                value = tag.get("value", "")
            else:
                continue
        else:
            value = tag.get("value", "")

        existing[name] = value

    purchase = _extract_purchase_json_from_edit_html(html_text)

    # Vue purchase JSON key -> 後台表單 name
    vue_to_form = {
        "line": "line",
        "fbName": "fbName",
        "fb": "fb",
        "memoProcess": "memoProcess",
        "memoFinance": "memoFinance",
        "address": "address",
        "areaId": "area_id",
        "lat": "lat",
        "lng": "lng",
        "progress": "progress",
        "email": "email",
        "phone": "phone",
        "period": "period",
        "invoiceNo": "invoice_no",
        "isTransfer": "is_transfer",
        "memo": "memo",
        "notice": "notice",
        "isCharge": "isCharge",
        "chargeDate": "chargeDate",
        "chargePayment": "chargePayment",
        "chargeInvoiceDate": "chargeInvoiceDate",
        "chargeAmount": "chargeAmount",
        "chargeInvoice": "chargeInvoice",
        "chargeNote": "chargeNote",
        "isRefund": "isRefund",
        "refundDate": "refundDate",
        "refundPayment": "refundPayment",
        "refundAmount": "refundAmount",
        "refundNumber": "refundNumber",
        "refundInvoiceDate": "refundInvoiceDate",
        "refundInvoiceAmount": "refundInvoiceAmount",
        "refundInvoice": "refundInvoice",
        "refundNote": "refundNote",
    }
    for vue_key, form_key in vue_to_form.items():
        if vue_key in purchase:
            val = purchase.get(vue_key)
            existing[form_key] = "" if val is None else str(val)

    existing["_token"] = csrf

    for k, v in overrides.items():
        existing[k] = "" if v is None else str(v)

    return existing


def _update_order_invoice_no_text(session, base_url, order_no, invoice_no_text):
    """
    只更新訂單修改頁的 invoice_no 欄位。
    其他欄位以 Vue purchase JSON 的真實值保留，避免靜態 HTML 的 radio/textarea
    樣板值造成加收、待退、服務狀態等欄位被誤改。
    """
    try:
        edit_id = _fetch_order_edit_id(session, order_no)
        if not edit_id:
            return False, f"找不到訂單 {order_no} 的編輯 ID"
        edit_url = f"{base_url}/purchase/edit/{edit_id}"
        get_resp = session.get(edit_url, headers=HEADERS, allow_redirects=True)
        if get_resp.status_code != 200:
            return False, f"無法開啟編輯頁面：HTTP {get_resp.status_code}"
        token_m = re.search(r'<meta name="csrf-token" content="([^"]+)"', get_resp.text)
        csrf = token_m.group(1) if token_m else ""
        if not csrf:
            token_m2 = re.search(r'name="_token"[^>]*value="([^"]+)"', get_resp.text)
            csrf = token_m2.group(1) if token_m2 else ""
        if not csrf:
            return False, "無法取得 CSRF token"

        payload = _build_purchase_edit_payload_from_page(
            get_resp.text,
            csrf,
            overrides={"invoice_no": invoice_no_text},
        )
        post_resp = session.post(
            edit_url,
            data=payload,
            headers={**HEADERS, "Content-Type": "application/x-www-form-urlencoded"},
            allow_redirects=True,
        )
        success = post_resp.status_code in (200, 302)
        return success, f"HTTP {post_resp.status_code}"
    except Exception as e:
        return False, str(e)


def _update_order_note(session, base_url, order_no, note):
    """
    更新處理備註 memoProcess。
    其餘欄位同樣用 Vue purchase JSON 的真實值保留，避免訂單修改頁靜態 HTML
    裡的 radio/textarea 樣板值誤改加收、待退、服務狀態等欄位。
    """
    try:
        edit_id = _fetch_order_edit_id(session, order_no)
        if not edit_id:
            return False, f"找不到訂單 {order_no} 的編輯 ID"
        edit_url = f"{base_url}/purchase/edit/{edit_id}"
        get_resp = session.get(edit_url, headers=HEADERS, allow_redirects=True)
        if get_resp.status_code != 200:
            return False, f"無法開啟編輯頁面：HTTP {get_resp.status_code}"
        token_m = re.search(r'<meta name="csrf-token" content="([^"]+)"', get_resp.text)
        csrf = token_m.group(1) if token_m else ""
        if not csrf:
            token_m2 = re.search(r'name="_token"[^>]*value="([^"]+)"', get_resp.text)
            csrf = token_m2.group(1) if token_m2 else ""
        if not csrf:
            return False, "無法取得 CSRF token"

        payload = _build_purchase_edit_payload_from_page(
            get_resp.text,
            csrf,
            overrides={"memoProcess": note},
        )
        post_resp = session.post(
            edit_url,
            data=payload,
            headers={**HEADERS, "Content-Type": "application/x-www-form-urlencoded"},
            allow_redirects=True,
        )
        success = post_resp.status_code in (200, 302)
        return success, f"HTTP {post_resp.status_code}"
    except Exception as e:
        return False, str(e)


_PERSON_HOUR_TAG_RE = re.compile(r"\*\*\d+-\d+\*\*")
LEMON_KEEP = "檸檬人勿動"


def merge_note_text(order_nos, combos):
    """合併訂單客人備註：訂單A＋訂單B合併X人X小時（多種人時用「、」）。"""
    return "＋".join(o for o in order_nos if o) + "合併" + "、".join(c for c in combos if c)


def add_lemon_keep(notice):
    """客服備註 **X-X** 後方加註「檸檬人勿動」；已有就不重複，沒有 **X-X** 就放最前面。"""
    notice = str(notice or "")
    if LEMON_KEEP in notice:
        return notice
    m = _PERSON_HOUR_TAG_RE.search(notice)
    return notice[:m.end()] + LEMON_KEEP + notice[m.end():] if m else LEMON_KEEP + notice


def _order_has_lemon(session, order_no):
    try:
        joined = "\n".join(_fetch_purchase_block_for_order_no(session, order_no).get("lines", []))
    except Exception:
        return False
    return bool(re.search(r"檸檬人\d", joined))


def _update_merge_notes(session, base_url, order_no, merge_text):
    """
    合併訂單備註（2026-11-11 依客服規則）：不再寫處理備註；只在客人備註(memo)
    加註「訂單A＋訂單B合併X人X小時」，專員為檸檬人的訂單在客服備註(notice)
    **X-X** 後方加註「檸檬人勿動」。原有備註內容保留。
    """
    try:
        lemon = _order_has_lemon(session, order_no)
        edit_id = _fetch_order_edit_id(session, order_no)
        if not edit_id:
            return False, f"找不到訂單 {order_no} 的編輯 ID"
        edit_url = f"{base_url}/purchase/edit/{edit_id}"
        get_resp = session.get(edit_url, headers=HEADERS, allow_redirects=True)
        if get_resp.status_code != 200:
            return False, f"無法開啟編輯頁面：HTTP {get_resp.status_code}"
        token_m = re.search(r'<meta name="csrf-token" content="([^"]+)"', get_resp.text) or re.search(r'name="_token"[^>]*value="([^"]+)"', get_resp.text)
        if not token_m:
            return False, "無法取得 CSRF token"
        payload = _build_purchase_edit_payload_from_page(get_resp.text, token_m.group(1))
        memo = str(payload.get("memo") or "")
        if merge_text not in memo:
            payload["memo"] = f"{memo}\n{merge_text}" if memo.strip() else merge_text
        if lemon:
            payload["notice"] = add_lemon_keep(payload.get("notice"))
        post_resp = session.post(edit_url, data=payload, headers={**HEADERS, "Content-Type": "application/x-www-form-urlencoded"}, allow_redirects=True)
        return post_resp.status_code in (200, 302), f"HTTP {post_resp.status_code}" + ("（含檸檬人勿動）" if lemon else "")
    except Exception as e:
        return False, str(e)


def _update_order_service_date(session, base_url, order_no, new_date_s, new_period_s="", phone=""):
    """
    把原訂單服務日期/時段改成新的。
    endpoint: GET /purchase/change_date/{edit_id}?phone={phone}
              POST /purchase/change_date/{edit_id}?phone={phone}
    表單欄位：
        name="date"    → value = "2026-07-02"
        name="section" → value = "09:00-16:00"（動態載入，直接 POST 正確值）
        name="_token"  → CSRF token
        name="area_id" → 從頁面抓
        name="clean_type_id" → 從頁面抓
    回傳 (成功bool, 訊息str)。
    """
    try:
        edit_id = _fetch_order_edit_id(session, order_no)
        if not edit_id:
            return False, f"找不到訂單 {order_no} 的編輯 ID"

        params = {}
        if phone:
            params["phone"] = str(phone)

        change_date_url = f"{base_url}/purchase/change_date/{edit_id}"
        get_resp = session.get(change_date_url, params=params, headers=HEADERS, allow_redirects=True)
        if get_resp.status_code != 200:
            return False, f"無法開啟修改日期頁面：HTTP {get_resp.status_code}"

        # 取 CSRF token
        token_m = re.search(r'<meta name="csrf-token" content="([^"]+)"', get_resp.text)
        csrf = token_m.group(1) if token_m else ""
        if not csrf:
            # 備用：從 hidden input 取
            token_m2 = re.search(r'name="_token"[^>]*value="([^"]+)"', get_resp.text)
            csrf = token_m2.group(1) if token_m2 else ""
        if not csrf:
            return False, "無法取得 CSRF token"

        # 取 area_id / clean_type_id
        area_m = re.search(r'name="area_id"[^>]*value="([^"]*)"', get_resp.text)
        clean_type_m = re.search(r'name="clean_type_id"[^>]*value="([^"]*)"', get_resp.text)
        area_id = area_m.group(1) if area_m else ""
        clean_type_id = clean_type_m.group(1) if clean_type_m else ""

        # 直接 POST：date 和 section 填入目標值
        # section 值格式為 "09:00-16:00"，與 period_s 相同
        data = {
            "_token": csrf,
            "date": str(new_date_s),
            "section": str(new_period_s) if new_period_s else "",
        }
        if area_id:
            data["area_id"] = area_id
        if clean_type_id:
            data["clean_type_id"] = clean_type_id

        post_resp = session.post(
            change_date_url, params=params, data=data,
            headers={**HEADERS, "Content-Type": "application/x-www-form-urlencoded"},
            allow_redirects=True,
        )
        if post_resp.status_code not in (200, 302):
            return False, f"HTTP {post_resp.status_code}"
        # 後台驗證失敗時也是 302 轉回 200，不能只看 HTTP；回查訂單卡片確認日期真的改了。
        try:
            joined = "\n".join(_fetch_purchase_block_for_order_no(session, order_no).get("lines", []))
            actual_date, _ = _parse_service_date_time_loose(joined)
        except Exception as exc:
            return False, f"已送出，但回查訂單日期失敗：{exc}"
        if actual_date != str(new_date_s):
            err = ""
            try:
                box = BeautifulSoup(post_resp.text or "", "html.parser").select_one(".alert-danger, .invalid-feedback, .help-block")
                err = box.get_text(" ", strip=True) if box else ""
            except Exception:
                pass
            return False, f"後台未改成功（訂單仍為 {actual_date or '未知'}）" + (f"：{err}" if err else "，可能該日期時段無法預約")
        return True, f"已改為 {actual_date}"
    except Exception as e:
        return False, str(e)





def _change_original_date_opening_lemons(
    session, base_url, order_no, target_date_s, period_s, person_count, phone="", allow_auto_lemon_shift=True,
):
    """訂單轉換第一段改日期：後台修改日期只接受新日期該時段有人力的時段。
    先直接改；改不過且允許自動補檸檬人時，比照手動做法先替檸檬人勾新日期同時段班別
    （人數＝原訂單人數，只用當天沒有衝突班別的檸檬人），再改一次。
    再改仍失敗就把本次補勾的檸檬人全部取消勾班，不留在班表上。
    回傳 (成功, 訊息, 補勾結果 dict, 本次補勾 [(id, name)])。
    """
    pre_shift = {"success": True, "assigned": [], "message": "新日期已有可用人力，未補勾檸檬人",
                 "protect_other_orders": True}
    ok, msg = _update_order_service_date(session, base_url, order_no, target_date_s, period_s, phone=phone)
    if ok:
        return ok, msg, pre_shift, []
    if not allow_auto_lemon_shift:
        pre_shift.update({"success": False, "message": "未勾選自動補檸檬人"})
        return False, msg, pre_shift, []
    if not period_s:
        pre_shift.update({"success": False, "message": "無法判斷原訂單時段，未補勾檸檬人"})
        return False, msg, pre_shift, []

    try:
        shift = ensure_lemon_cleaner_shifts(
            session=session, base_url=base_url, service_date=target_date_s,
            period_s=period_s, person_count=str(max(1, int(person_count or 1))),
        ) or {}
    except Exception as exc:
        shift = {"success": False, "assigned": [], "message": f"補勾檸檬人失敗：{exc}"}
    added = [(str(i), str(n)) for i, n in zip(shift.get("assigned_ids") or [], shift.get("assigned") or []) if i]
    pre_shift = {**shift, "protect_other_orders": True}
    if not added:
        return False, f"{msg}；新日期補勾檸檬人沒有補到人（{shift.get('message') or '未知'}）", pre_shift, []

    ok, msg2 = _update_order_service_date(session, base_url, order_no, target_date_s, period_s, phone=phone)
    if ok:
        return True, f"{msg2}（先補勾檸檬人：{'、'.join(n for _, n in added)}）", pre_shift, added

    note = ""
    try:
        note = release_unused_lemon_shifts(session, base_url, target_date_s, period_s, added, order_failed=True).get("message", "")
    except Exception as exc:
        note = f"⚠️ 取消補勾檸檬人失敗，請手動取消：{exc}"
    detail = f"已先補勾檸檬人 {'、'.join(n for _, n in added)} 仍改不過去：{msg2}"
    return False, detail + (f"；{note}" if note else ""), pre_shift, []


def assign_lemon_cleaners_to_order(session, base_url, order_no_a, service_date, period_s, person_count, allow_auto_lemon_shift=False):
    """
    原訂單A換人：
    1. GET 排班修改頁，若各槽位已有可換班人員則直接換
    2. 若排班頁沒有人（無可換班候選），且 allow_auto_lemon_shift=True 才會先去勾檸檬人
       班表，再重取頁面換人；預設不會自動勾班，避免查無班表就自動幫忙勾人。
    不預先全量勾班，避免把其他訂單的檸檬人班別干擾掉。
    """
    purchase_id = _fetch_order_edit_id(session, order_no_a)
    if not purchase_id:
        return {"success": False, "message": f"無法取得訂單 {order_no_a} 的後台 ID"}

    def _lemon_name_no(name):
        m = re.search(r"檸檬人\s*(\d+)", str(name or ""))
        return int(m.group(1)) if m else 9999

    def _pick_lemon(slot_map, used, occupied, unassigned):
        candidates = [
            (k.strip(), v) for k, v in slot_map.items()
            if "檸檬人" in k
            and _staff_name_key(k) not in used
            and _staff_name_key(k) not in occupied
            and _staff_name_key(k) in unassigned
        ]
        candidates.sort(key=lambda x: _lemon_name_no(x[0]))
        return candidates[0] if candidates else None

    try:
        unassigned_names = set(_get_unassigned_staff_for_period(
            session, base_url, service_date, period_s,
        ).get("names") or set())
        occupied_names = _get_occupied_staff_for_period(
            session, base_url, service_date, period_s,
            exclude_purchase_id=purchase_id,
        )
    except Exception as exc:
        return {"success": False, "message": f"無法確認未安排人力，已停止換班：{exc}"}

    csrf, origin_ids, slots = _get_schedule_edit_info(session, base_url, service_date, purchase_id)
    if not slots:
        return {"success": False, "message": "無法取得排班修改頁，請手動操作"}

    n = int(person_count)
    used_names = set()
    shift_choices = []
    assigned_names = []
    need_lemon_count = 0

    # 第一輪：看排班頁有沒有檸檬人可選
    # shift_choices 和 assigned_names 必須同步增長（用 None 佔位），避免索引錯位
    for i, slot_map in enumerate(slots):
        if i >= n:
            break
        entry = _pick_lemon(slot_map, used_names, occupied_names, unassigned_names)
        if entry:
            shift_choices.append(entry[1])
            assigned_names.append(entry[0])
            used_names.add(_staff_name_key(entry[0]))
        else:
            # 這個槽位排班頁沒有檸檬人，需要先去勾班
            shift_choices.append(None)
            assigned_names.append(None)
            need_lemon_count += 1

    # 若有槽位沒有檸檬人可選，且客服有勾選自動補檸檬人，先勾班再重取頁面
    pre_shift_result = {"success": True, "assigned": [], "message": "排班頁已有檸檬人，無需額外勾班"}
    if need_lemon_count > 0:
        if not allow_auto_lemon_shift:
            return {
                "success": False,
                "message": (
                    f"排班頁有 {need_lemon_count} 個槽位查無可換班的檸檬人，"
                    f"若需要系統自動補檸檬人班表，請勾選「查無班表時自動補檸檬人」後再試一次；"
                    f"否則請至後台手動勾班。"
                ),
                "assigned": [],
            }
        pre_shift_result = ensure_lemon_cleaner_shifts(
            session=session, base_url=base_url,
            service_date=service_date, period_s=period_s,
            person_count=str(need_lemon_count),
        )
        # 重取排班修改頁
        csrf, origin_ids, slots = _get_schedule_edit_info(session, base_url, service_date, purchase_id)
        if not slots:
            return {"success": False, "message": "勾班後無法重取排班修改頁，請手動操作"}
        try:
            unassigned_names = set(_get_unassigned_staff_for_period(
                session, base_url, service_date, period_s,
            ).get("names") or set())
            occupied_names = _get_occupied_staff_for_period(
                session, base_url, service_date, period_s,
                exclude_purchase_id=purchase_id,
            )
        except Exception as exc:
            return {"success": False, "message": f"無法確認未安排人力，已停止換班：{exc}"}
        # 重新填入 None 的槽位
        for i, slot_map in enumerate(slots):
            if i >= n:
                break
            if shift_choices[i] is None:
                entry = _pick_lemon(slot_map, used_names, occupied_names, unassigned_names)
                if entry:
                    shift_choices[i] = entry[1]
                    assigned_names[i] = entry[0]
                    used_names.add(_staff_name_key(entry[0]))
                else:
                    return {
                        "success": False,
                        "message": f"槽位 {i+1} 勾班後仍找不到可用的檸檬人，請手動操作",
                        "pre_shift_result": pre_shift_result,
                    }

    # 過濾掉 None（避免 None 混入名單；同時不覆蓋 n=person_count）
    assigned_names = [name for name in assigned_names if name]

    # 寫入前重查，防止挑選後被另一筆訂單先占用。
    try:
        unassigned_before_post = set(_get_unassigned_staff_for_period(
            session, base_url, service_date, period_s,
        ).get("names") or set())
        occupied_before_post = _get_occupied_staff_for_period(
            session, base_url, service_date, period_s,
            exclude_purchase_id=purchase_id,
        )
    except Exception as exc:
        return {"success": False, "message": f"無法確認未安排人力，已停止換班：{exc}"}
    conflicts = sorted({
        _staff_name_key(name) for name in assigned_names
        if _staff_name_key(name) in occupied_before_post
    })
    if conflicts:
        return {
            "success": False,
            "assigned": [],
            "message": (
                "已停止換班：候選人力已被其他重疊訂單占用（"
                + "、".join(conflicts)
                + "），未動用其他訂單人力。"
            ),
        }
    no_longer_unassigned = sorted({
        _staff_name_key(name) for name in assigned_names
        if _staff_name_key(name) not in unassigned_before_post
    })
    if no_longer_unassigned:
        return {
            "success": False,
            "assigned": [],
            "message": (
                "已停止換班：候選人力已不在灰底「未配班」名單（"
                + "、".join(no_longer_unassigned)
                + "）。"
            ),
        }

    fields = [("_token", csrf), ("_method", "PUT")]
    for oid in origin_ids[:n]:
        fields.append(("originShiftId[]", oid))
    for j, sid in enumerate(shift_choices[:n]):
        fields.append((f"shiftId[{j}]", sid))
    post_resp = session.post(
        f"{base_url}/schedule/edit",
        params={"date": service_date, "purchase_id": purchase_id},
        data=fields, headers=HEADERS, allow_redirects=True,
    )
    success = post_resp.status_code in (200, 302)
    # actual_person_count：從 originShiftId 數量取得訂單實際人數（最準確）
    actual_person_count = len(origin_ids) if origin_ids else n
    return {
        "success": success,
        "assigned": assigned_names,
        "actual_person_count": actual_person_count,
        "pre_shift_result": pre_shift_result,
        "message": f"已換為檸檬人：{'、'.join(assigned_names)}" if success else f"POST 失敗：HTTP {post_resp.status_code}",
    }


def _assign_mixed_cleaners_to_order(session, base_url, order_no, service_date, period_s, person_count, allow_auto_lemon_shift=False):
    """
    v8.4 混合配班：優先用排班頁現有一般專員，不足再補檸檬人。
    v8.13：是否預先勾檸檬人班表改由 allow_auto_lemon_shift 控制。
    回傳 dict: success / assigned / assigned_types / message
    """
    purchase_id = _fetch_order_edit_id(session, order_no)
    if not purchase_id:
        return {"success": False, "message": f"無法取得訂單 {order_no} 的後台 ID"}
    n = int(person_count)
    try:
        unassigned_names = set(_get_unassigned_staff_for_period(
            session, base_url, service_date, period_s,
        ).get("names") or set())
        occupied_names = _get_occupied_staff_for_period(
            session, base_url, service_date, period_s,
            exclude_purchase_id=purchase_id,
        )
    except Exception as exc:
        return {"success": False, "message": f"無法確認未安排人力，已停止配班：{exc}"}
    if allow_auto_lemon_shift:
        pre_shift_result = ensure_lemon_cleaner_shifts(session=session, base_url=base_url, service_date=service_date, period_s=period_s, person_count=person_count)
    else:
        pre_shift_result = {"success": True, "assigned": [], "message": "未勾選自動補檸檬人，跳過預先勾班"}
    preferred_lemon_names = list(pre_shift_result.get("assigned") or [])
    csrf, origin_ids, slots = _get_schedule_edit_info(session, base_url, service_date, purchase_id)
    if not slots:
        return {"success": False, "message": "無法取得排班修改頁，請手動操作"}
    if allow_auto_lemon_shift:
        try:
            unassigned_names = set(_get_unassigned_staff_for_period(
                session, base_url, service_date, period_s,
            ).get("names") or set())
            occupied_names = _get_occupied_staff_for_period(
                session, base_url, service_date, period_s,
                exclude_purchase_id=purchase_id,
            )
        except Exception as exc:
            return {"success": False, "message": f"無法確認未安排人力，已停止配班：{exc}"}
    shift_choices = []
    assigned_names = []
    assigned_types = []
    used_names = set()

    def _lemon_no(name):
        m = re.search(r"檸檬人\s*(\d+)", str(name or ""))
        return int(m.group(1)) if m else 9999

    for i, slot_map in enumerate(slots):
        if i >= n:
            break
        chosen = None
        chosen_type = None
        # 優先：一般專員
        normal_candidates = [
            (name_key.strip(), sid) for name_key, sid in slot_map.items()
            if "檸檬人" not in name_key
            and _staff_name_key(name_key) not in used_names
            and _staff_name_key(name_key) not in occupied_names
            and _staff_name_key(name_key) in unassigned_names
        ]
        if normal_candidates:
            chosen = normal_candidates[0]
            chosen_type = "一般"
        # 備用：檸檬人
        if not chosen:
            lemon_candidates = [
                (name_key.strip(), sid) for name_key, sid in slot_map.items()
                if "檸檬人" in name_key
                and _staff_name_key(name_key) not in used_names
                and _staff_name_key(name_key) not in occupied_names
                and _staff_name_key(name_key) in unassigned_names
            ]
            preferred = [c for c in lemon_candidates if c[0] in preferred_lemon_names]
            others = [c for c in lemon_candidates if c[0] not in preferred_lemon_names]
            preferred.sort(key=lambda x: _lemon_no(x[0]))
            others.sort(key=lambda x: _lemon_no(x[0]))
            all_lemon = preferred + others
            if all_lemon:
                chosen = all_lemon[0]
                chosen_type = "檸檬人"
        if chosen:
            shift_choices.append(chosen[1])
            assigned_names.append(chosen[0])
            assigned_types.append(chosen_type)
            used_names.add(_staff_name_key(chosen[0]))
        else:
            return {"success": False, "message": f"槽位 {i+1} 找不到可用人員（一般專員或檸檬人），請手動操作", "assigned": assigned_names, "assigned_types": assigned_types}
    try:
        unassigned_before_post = set(_get_unassigned_staff_for_period(
            session, base_url, service_date, period_s,
        ).get("names") or set())
        occupied_before_post = _get_occupied_staff_for_period(
            session, base_url, service_date, period_s,
            exclude_purchase_id=purchase_id,
        )
    except Exception as exc:
        return {"success": False, "message": f"無法確認未安排人力，已停止配班：{exc}"}
    conflicts = sorted({
        _staff_name_key(name) for name in assigned_names
        if _staff_name_key(name) in occupied_before_post
    })
    if conflicts:
        return {
            "success": False,
            "assigned": [],
            "assigned_types": [],
            "message": (
                "已停止配班：候選人力已被其他重疊訂單占用（"
                + "、".join(conflicts)
                + "），未動用其他訂單人力。"
            ),
        }
    no_longer_unassigned = sorted({
        _staff_name_key(name) for name in assigned_names
        if _staff_name_key(name) not in unassigned_before_post
    })
    if no_longer_unassigned:
        return {
            "success": False,
            "assigned": [],
            "assigned_types": [],
            "message": (
                "已停止配班：候選人力已不在灰底「未配班」名單（"
                + "、".join(no_longer_unassigned)
                + "）。"
            ),
        }
    fields = [("_token", csrf), ("_method", "PUT")]
    for oid in origin_ids:
        fields.append(("originShiftId[]", oid))
    for j, sid in enumerate(shift_choices):
        fields.append((f"shiftId[{j}]", sid))
    post_resp = session.post(f"{base_url}/schedule/edit", params={"date": service_date, "purchase_id": purchase_id}, data=fields, headers=HEADERS, allow_redirects=True)
    success = post_resp.status_code in (200, 302)
    normal_count = assigned_types.count("一般")
    lemon_count = assigned_types.count("檸檬人")
    detail = []
    if normal_count:
        detail.append(f"一般專員 {normal_count} 位")
    if lemon_count:
        detail.append(f"檸檬人 {lemon_count} 位")
    return {
        "success": success, "assigned": assigned_names, "assigned_types": assigned_types,
        "pre_shift_result": pre_shift_result,
        "message": f"配班已設為：{'、'.join(assigned_names)}（{'＋'.join(detail)}）" if success else f"POST 失敗：HTTP {post_resp.status_code}",
    }


# =========================================================
# 訂單轉換（一對一，原有邏輯）& 一對多（v8.4 新增）
# =========================================================

def convert_order(
    env_name, backend_email, backend_password, order_no_a,
    new_person, new_hour, new_date_s, new_period_s, clean_type_id="1",
    allow_auto_lemon_shift=False,
):
    """一對一訂單轉換：原單A全換檸檬人，建折價券，建新單B。"""
    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗，請確認帳號密碼")
    block_a = _fetch_purchase_block_for_order_no(session, order_no_a)
    lines_a = block_a.get("lines", [])
    joined_a = "\n".join(lines_a)
    service_date_a, period_a_raw = _parse_service_date_time_loose(joined_a)
    address_a = _extract_address_line(lines_a)
    payway_a = normalize_booking_payway(_extract_payway_line(joined_a))
    fare_a = _extract_fare_line(joined_a) or "0"
    service_amount_a = _service_amount_from_block(joined_a, fare_a)
    phone_a = _extract_phone_from_block_lines(lines_a)
    region_a = get_region_by_address(address_a, ACCOUNTS) or "台北"
    if not phone_a:
        raise Exception(f"無法從訂單 {order_no_a} 取得客人電話，請手動確認")
    if not service_amount_a or service_amount_a == "0":
        raise Exception(f"訂單 {order_no_a} 金額為 0 或無法取得，請確認訂單付款狀態")
    if not service_date_a:
        raise Exception(f"訂單 {order_no_a} 無法取得服務日期")
    if not address_a:
        raise Exception(f"訂單 {order_no_a} 無法取得服務地址")
    today_str = date.today().strftime("%Y-%m-%d")
    coupon_prefix = _coupon_prefix(region_a, order_no_a[-4:])
    coupon_discount = int(float(str(service_amount_a).replace(",", "")))
    token_booking = get_csrf_token(session)
    member_payload = get_member(session, phone_a, token_booking, clean_type_id)
    if not member_payload:
        raise Exception(f"電話 {phone_a} 查無會員資料")
    coupon_code = _build_coupon_via_session(
        session, base_url, title=_coupon_title(member_payload, order_no_a, phone_a, coupon_discount),
        discount=coupon_discount, date_s=today_str, date_e=service_date_a,
        prefix=coupon_prefix, piece=2, regions=["台北", "台中"], service_items=["居家清潔", "裝修細清"],
    )
    if not coupon_code or coupon_code == coupon_prefix:
        raise Exception(f"折價券建立失敗，請至後台確認")
    lookup_result = {"session": session, "token": token_booking, "phone": phone_a, "member_payload": member_payload, "base_url": base_url, "env_name": env_name}
    order_b_result = quick_create_order(
        env_name=env_name, payway=payway_a, region=region_a, lookup_result=lookup_result,
        address=address_a, clean_type_id=clean_type_id, date_s=new_date_s,
        period_s=new_period_s, hour=new_hour, person=new_person, discount_code=coupon_code,
        allow_auto_lemon_shift=allow_auto_lemon_shift,
    )
    order_no_b = order_b_result["order_no"]
    combo_desc = f"{new_person}人{new_hour}小時"
    _due_b, mark_paid_ok, mark_paid_msg, invoice_note_ok, invoice_note_msg = settle_zero_due_order(session, base_url, order_no_b)
    line_msg = build_line_message(order_b_result)
    lemon_result = assign_lemon_cleaners_to_order(
        session=session, base_url=base_url, order_no_a=order_no_a,
        service_date=service_date_a, period_s=new_period_s, person_count=new_person,
        allow_auto_lemon_shift=True,
    )
    # 換完檸檬人後才寫備註，客服備註才判斷得到檸檬人。
    note_a = note_b = merge_note_text([order_no_a, order_no_b], [combo_desc])
    note_a_ok, note_a_msg = _update_merge_notes(session, base_url, order_no_a, note_a)
    note_b_ok, note_b_msg = _update_merge_notes(session, base_url, order_no_b, note_b)
    return {
        "order_no_a": order_no_a, "order_no_b": order_no_b, "coupon_code": coupon_code,
        "lemon_result": lemon_result, "coupon_discount": coupon_discount,
        "service_date_a": service_date_a, "combo_desc": combo_desc,
        "note_a": note_a, "note_b": note_b,
        "note_a_ok": note_a_ok, "note_a_msg": note_a_msg,
        "note_b_ok": note_b_ok, "note_b_msg": note_b_msg,
        "mark_paid_ok": mark_paid_ok, "mark_paid_msg": mark_paid_msg,
        "invoice_note_ok": invoice_note_ok, "invoice_note_msg": invoice_note_msg,
        "edit_url_a": f"{base_url}/purchase/edit/{order_no_a.replace('LC00', '')}",
        "purchase_url_a": f"{base_url}/purchase?orderNo={order_no_a}",
        "line_message": line_msg, "order_b_result": order_b_result, "region": region_a,
    }


def convert_order_stage1_reassign_original(
    env_name, backend_email, backend_password, order_no_a, target_date_s=None, clean_type_id="1",
    allow_auto_lemon_shift=True,
):
    """
    訂單轉換第一階段：只處理原訂單A。把服務日期改到指定的新日期，
    再從後台當下已有的可用班表中換成檸檬人。若開啟自動補檸檬人，
    只能補當日沒有任何班別的人；已有班別的專員一律跳過。

    target_date_s 沒給的話就不改日期，只做換人為檸檬人。

    回傳的 dict 帶著第二階段（建新訂單）需要的所有資訊，第二階段直接把這個
    dict 傳進 convert_order_stage2_create_new_orders 即可，不用再重新查一次
    原訂單A。
    """
    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗，請確認帳號密碼")

    # ── Step 1: 查原訂單A ─────────────────────────────────────────
    block_a = _fetch_purchase_block_for_order_no(session, order_no_a)
    lines_a = block_a.get("lines", [])
    joined_a = "\n".join(lines_a)
    service_date_a, period_a_raw = _parse_service_date_time_loose(joined_a)
    address_a = _extract_address_line(lines_a)
    payway_a = _extract_payway_line(joined_a)
    phone_a = _extract_phone_from_block_lines(lines_a)
    region_a = get_region_by_address(address_a, ACCOUNTS) or "台北"
    fare_a = _extract_fare_line(joined_a) or "0"
    service_amount_a = _service_amount_from_block(joined_a, fare_a)
    try:
        service_amount_a_int = int(float(str(service_amount_a or "0").replace(",", "")))
    except Exception:
        service_amount_a_int = 0

    person_a = 0
    try:
        _edit_id_a = _fetch_order_edit_id(session, order_no_a)
        if _edit_id_a:
            _edit_resp_a = session.get(f"{base_url}/purchase/edit/{_edit_id_a}", headers=HEADERS, allow_redirects=True)
            if _edit_resp_a.status_code == 200:
                _pm = re.search(r'name=["\'"]person["\'"][^>]*value=["\'"]?(\d+)["\'"]?', _edit_resp_a.text, re.I)
                if not _pm:
                    _pm = re.search(r'value=["\'"]?(\d+)["\'"]?[^>]*name=["\'"]person["\'"]?', _edit_resp_a.text, re.I)
                if _pm:
                    person_a = int(_pm.group(1))
                _price_m = re.search(r'name=["\'"]price["\'"][^>]*value=["\'"]?([\d.]+)["\'"]?', _edit_resp_a.text, re.I)
                if _price_m and not service_amount_a_int:
                    try:
                        _price_no_tax = float(_price_m.group(1))
                        service_amount_a_int = int(round(_price_no_tax * 1.05))
                    except Exception:
                        pass
    except Exception:
        pass

    if not person_a:
        _person_str, _ = _extract_person_hour_line(joined_a)
        if _person_str and _person_str.isdigit():
            person_a = int(_person_str)
    if not person_a:
        person_a = 2  # 最後 fallback

    if not phone_a:
        raise Exception(f"無法從訂單 {order_no_a} 取得客人電話")
    if not address_a:
        raise Exception(f"訂單 {order_no_a} 無法取得服務地址")
    if not service_date_a:
        raise Exception(f"訂單 {order_no_a} 無法取得服務日期")

    # ── Step 2: 查會員 ────────────────────────────────────────────
    token_booking = get_csrf_token(session)
    member_payload = get_member(session, phone_a, token_booking, clean_type_id)
    if not member_payload:
        raise Exception(f"電話 {phone_a} 查無會員資料")
    lookup_result = {
        "session": session, "token": token_booking, "phone": phone_a,
        "member_payload": member_payload, "base_url": base_url, "env_name": env_name,
    }

    # ── Step 3: 原訂單A 改日期 → 用既有班表／安全補檸檬人換人 ───
    target_date_a = target_date_s or service_date_a
    period_a_for_assign = period_a_raw.replace(" ", "") if period_a_raw else ""
    pre_shift_a = {
        "success": True, "assigned": [],
        "message": "已開啟安全補檸檬人" if allow_auto_lemon_shift else "未勾選自動補檸檬人",
        "protect_other_orders": True,
    }

    opened_lemons = []
    if target_date_a and target_date_a != service_date_a:
        date_change_ok, date_change_msg, pre_shift_a, opened_lemons = _change_original_date_opening_lemons(
            session, base_url, order_no_a, target_date_a, period_a_for_assign, person_a,
            phone=phone_a, allow_auto_lemon_shift=allow_auto_lemon_shift,
        )
    else:
        date_change_ok = True
        date_change_msg = "日期相同，無須修改"
        target_date_a = service_date_a

    if date_change_ok:
        lemon_result_a = assign_lemon_cleaners_to_order(
            session=session, base_url=base_url, order_no_a=order_no_a,
            service_date=target_date_a, period_s=period_a_for_assign, person_count=str(person_a),
            allow_auto_lemon_shift=True,
        )
    else:
        # 日期沒改成功就不換班，避免在錯的日期勾檸檬人。
        lemon_result_a = {"success": False, "assigned": [], "message": f"原訂單日期修改失敗，未換檸檬人：{date_change_msg}"}
    if date_change_ok and opened_lemons:
        # 為了改日期先補勾的檸檬人，換班後仍在「未配班」的（沒用到）取消勾班。
        try:
            release = release_unused_lemon_shifts(
                session, base_url, target_date_a, period_a_for_assign, opened_lemons, order_failed=False,
            )
            if release.get("message"):
                lemon_result_a["lemon_release"] = release["message"]
        except Exception as exc:
            lemon_result_a["lemon_release"] = f"⚠️ 取消未用檸檬人勾班失敗：{exc}"
    lemon_result_a["date_change_ok"] = date_change_ok
    lemon_result_a["date_change_msg"] = date_change_msg
    lemon_result_a["new_service_date"] = target_date_a
    lemon_result_a["pre_shift_a"] = pre_shift_a
    if lemon_result_a.get("actual_person_count"):
        person_a = lemon_result_a["actual_person_count"]

    return {
        "order_no_a": order_no_a, "session": session, "base_url": base_url, "env_name": env_name,
        "phone_a": phone_a, "address_a": address_a, "payway_a": payway_a, "region_a": region_a,
        "person_a": person_a, "service_amount_a_int": service_amount_a_int,
        "period_a_raw": period_a_raw, "service_date_a": service_date_a,
        "target_date_a": target_date_a, "clean_type_id": clean_type_id,
        "lookup_result": lookup_result, "member_payload": member_payload,
        "lemon_result_a": lemon_result_a,
        # 新單沿用原訂單A的發票設定（三聯式／二聯載具／捐贈）
        "invoice_kwargs_a": _invoice_kwargs_from_block(
            lines_a, (member_payload.get("member", {}) or {}).get("email", "")),
    }


def _append_conversion_change_order(stage1_result, all_nos_str, refund_amount, charge_amount):
    """v8.73／v8.78：訂單轉換完要退款時，直接新增一筆清潔異動到該地區「清潔異動」工作表。

    - 退款（新訂單合計少於原訂單A）：異動服務退款，狀態待退款（VIP 待返儲值金），
      S 欄＝退款金額，R 欄依原訂單付款方式（ATM 會同步 ATM 工作表負數）。
    - 加收（新訂單合計超過原訂單A）：v8.78 起不放清潔異動，差額由新訂單直接向客人收款。
    訂單編號（G 欄）寫原訂單A，備註（J 欄）寫轉換的合併單號與金額。
    """
    from memo_system import change_order as co

    refund_amount = max(int(refund_amount or 0), 0)
    charge_amount = max(int(charge_amount or 0), 0)
    if not refund_amount:
        if charge_amount:
            return {"ok": True, "skipped": True,
                    "message": f"新訂單超過原訂單，差額 {charge_amount} 元由新訂單向客人收款，不需新增清潔異動"}
        return {"ok": True, "skipped": True, "message": "金額一致，不需新增清潔異動"}
    order_no_a = stage1_result["order_no_a"]
    session = stage1_result["session"]
    region = stage1_result.get("region_a") or "台北"
    if region not in co.supported_regions():
        return {"ok": False, "message": f"清潔異動工作表不支援地區「{region}」，請手動新增"}
    co.set_env(stage1_result.get("env_name") or "prod")
    order = co.fetch_order_basic(order_no_a, session) or {}
    if not order:
        return {"ok": False, "message": f"查不到原訂單 {order_no_a}，請手動新增清潔異動"}
    order.setdefault("payway", stage1_result.get("payway_a", ""))
    # VIP 判斷與第二段新單同一計價等級；讀不到會員餘額時改看原訂單付款方式。
    try:
        is_vip = (customer_tier("existing", account_balance(stage1_result.get("member_payload"))) == "vip"
                  if load_config()["enabled"] else normalize_booking_payway(order.get("payway")) == "儲值金")
    except Exception:
        is_vip = "儲值金" in str(order.get("payway") or stage1_result.get("payway_a") or "")
    customer_type = "VIP" if is_vip else "一般客"
    target = stage1_result.get("target_date_a") or stage1_result.get("service_date_a")
    try:
        service_date = datetime.strptime(str(target)[:10], "%Y-%m-%d").date()
    except Exception:
        service_date = None
    base = {
        "A": "清潔", "D": order.get("line_url", ""), "E": co._today_taipei_str(),
        "F": customer_type, "G": order_no_a,
        "H": order.get("customer_name", ""),
        "I": co._format_service_datetime(service_date, order.get("period_text", "")) if service_date else "",
    }
    row = {**base,
           "B": "待返儲值金" if is_vip else co.STATUS_PENDING_REFUND, "C": co.TYPE_REFUND,
           "J": co._with_change_date(f"訂單轉換 {all_nos_str} 合併服務，新訂單合計少於原訂單，退費 ${refund_amount}"),
           "R": co._refund_payway(order), "S": refund_amount,
           "X": order.get("invoice_no", ""),
           "Y": "三聯" if order.get("carrier_type") == "三聯式" else "二聯"}
    kind = f"待退款 {refund_amount} 元"
    res = co.append_rows_to_sheet(region, [row])
    if res.get("written"):
        msg = f"已新增清潔異動（{region}，第 {res.get('start_row')} 列）：{row['B']}／{kind}"
        if res.get("errors"):
            msg += "；⚠️ " + "；".join(res["errors"])
        return {"ok": True, "message": msg, "row": row, "sheet_row": res.get("start_row")}
    return {"ok": False, "message": "清潔異動寫入失敗：" + "；".join(res.get("errors") or ["未知原因"])}


def convert_order_stage2_create_new_orders(stage1_result, new_orders):
    """
    v2026.07.10：訂單轉換第二階段（跟儲值金補價差的分階段介面一致）——用
    第一階段的結果，建折價券（所有新單券額加總最多等於原訂單A服務金額，
    新單超出時保留應付差額）並建立新訂單B1/B2/B3...，最後比對「原訂單A
    的服務金額」跟「新訂單合計金額」是否有差額，有差額會在結果的 ph_warning
    裡明確標示出來，不會默默忽略。
    """
    lemon_result_a = stage1_result.get("lemon_result_a") or {}
    if not lemon_result_a.get("date_change_ok", True):
        raise Exception("原訂單A日期修改失敗，已停止建立新訂單B，請先完成第一段。")
    if not lemon_result_a.get("success"):
        raise Exception(
            "原訂單A無法用後台當下已有班表完成配班，已停止建立新訂單B。"
            "系統不會改寫已有班別或動到其他客人的專員，請先由人工處理班表。"
        )

    session = stage1_result["session"]
    base_url = stage1_result["base_url"]
    env_name = stage1_result["env_name"]
    order_no_a = stage1_result["order_no_a"]
    address_a = stage1_result["address_a"]
    payway_a = normalize_booking_payway(stage1_result["payway_a"])
    if not payway_a:
        raise Exception(
            f"原訂單付款方式解析失敗：讀到「{stage1_result.get('payway_a', '')}」。"
            "付款方式必須是信用卡、ATM、儲值金或藍新ATM。"
        )
    region_a = stage1_result["region_a"]
    clean_type_id = stage1_result["clean_type_id"]
    lookup_result = stage1_result["lookup_result"]
    member_payload = stage1_result["member_payload"]
    service_amount_a_int = stage1_result["service_amount_a_int"]
    person_a = stage1_result["person_a"]

    today_str = date.today().strftime("%Y-%m-%d")
    new_order_results = []
    new_order_nos = []
    remaining_coupon_budget = max(int(service_amount_a_int or 0), 0)

    for idx, new_order in enumerate(new_orders):
        new_date_s = new_order["date_s"]
        new_period_s = new_order["period_s"]
        new_hour = str(new_order["hour"])
        new_person = str(new_order["person"])

        try:
            _day_type_new = _day_type_from_date(new_date_s)
            # 優惠券金額與新單金額必須用同一個計價等級（大掃除期間 VIP／一般客單價）。
            _tier_new = customer_tier("existing", account_balance(member_payload)) if load_config()["enabled"] else "regular"
            _unit_price_new = service_unit_price(new_date_s, _tier_new)
            _person_hours_new = int(new_person) * int(float(new_hour))
            price_with_tax = _unit_price_new * _person_hours_new
            if price_with_tax <= 0 and payway_a != "儲值金":
                raise Exception(f"金額計算為 0（{new_person}人{new_hour}小時），請確認設定")

            coupon_prefix = _coupon_prefix(region_a, f"c{order_no_a[-3:]}{idx+1}{datetime.now().strftime('%H%M%S')}")
            coupon_discount = min(price_with_tax, remaining_coupon_budget)
            coupon_code = ""

            # 折價券是成單步驟 10（優惠代碼），查到班表時段後才建立；
            # 查無時段時不建券，避免留下沒用到的折價券。
            def _make_coupon(idx=idx, coupon_prefix=coupon_prefix, coupon_discount=coupon_discount, new_date_s=new_date_s):
                if coupon_discount <= 0:
                    return ""
                code = _build_coupon_via_session(
                    session, base_url,
                    title=_coupon_title(member_payload, order_no_a, amount=coupon_discount),
                    discount=coupon_discount,
                    date_s=today_str, date_e=new_date_s,
                    prefix=coupon_prefix, piece=1,
                    regions=[region_a] if region_a else ["台北", "台中"],
                    service_items=["居家清潔", "裝修細清"],
                )
                if not code:
                    raise Exception(
                        f"折價券建立失敗：prefix={coupon_prefix}，折抵金額={coupon_discount}。"
                        "已停止建立新訂單，避免後台 /booking/single 因無效優惠碼回 500。"
                    )
                return code

            order_result = quick_create_order(
                env_name=env_name, payway=payway_a, region=region_a,
                lookup_result=lookup_result, address=address_a,
                clean_type_id=clean_type_id, date_s=new_date_s, period_s=new_period_s,
                hour=new_hour, person=new_person, discount_code=_make_coupon,
                pricing_tier=_tier_new,
                allow_auto_lemon_shift=bool(new_order.get("allow_lemon", False)),
                # 發票與原訂單A相同（儲值金訂單不帶發票欄位）
                **({} if payway_a == "儲值金" else (stage1_result.get("invoice_kwargs_a") or {})),
            )
            coupon_code = order_result.get("discount_code", "")
            if coupon_code:
                remaining_coupon_budget -= coupon_discount
            new_order_nos.append(order_result["order_no"])

            # 總金額扣車馬費為 0：不開立發票＋已付款（回查確認）。
            service_due, mark_paid_ok, mark_paid_msg, invoice_note_ok, invoice_note_msg = settle_zero_due_order(session, base_url, order_result["order_no"])

            # v2026.07.10：訂單轉換的 LINE 訊息改成「原訂單A＋新訂單B 合併
            # 訂單」的格式，另起一行顯示新訂單真正的服務時間，且不顯示
            # 服務金額（僅全額折抵時隱藏；若有補差額則要保留金額）。
            _new_period_disp = _format_period_display(new_period_s.replace(" ", ""), new_person)
            order_result["merged_service_time_line"] = (
                f"服務時間 : {order_no_a}＋{order_result['order_no']}  合併訂單\n"
                f"                      實際服務時間：{new_date_s.replace('-', '/')} {_new_period_disp}"
            )
            customer_due = max(price_with_tax - coupon_discount, 0)
            order_result["hide_amount_line"] = (customer_due == 0)
            order_result["customer_due"] = customer_due

            new_order_results.append({
                "index": idx + 1, "order_no": order_result["order_no"],
                "date_s": new_date_s, "period_s": new_period_s,
                "hour": new_hour, "person": new_person,
                "price_with_tax": price_with_tax, "coupon_code": coupon_code,
                "coupon_discount": coupon_discount, "customer_due": customer_due,
                "coupon_budget_remaining": remaining_coupon_budget,
                "coupon_prefix": coupon_prefix, "assign_result": {"success": True, "message": "由後台建單時自動配班"},
                "order_result": order_result,
                "line_message": build_line_message(order_result),
                "mark_paid_ok": mark_paid_ok, "mark_paid_msg": mark_paid_msg,
                "invoice_note_ok": invoice_note_ok, "invoice_note_msg": invoice_note_msg,
                "error": None,
            })
        except Exception as e:
            new_order_results.append({
                "index": idx + 1, "date_s": new_date_s, "period_s": new_period_s,
                "hour": new_hour, "person": new_person, "order_no": None,
                "error": str(e),
                "debug": (
                    f"第二段B{idx+1}：payway={payway_a}，coupon_prefix={locals().get('coupon_prefix', '')}，"
                    f"coupon_code={locals().get('coupon_code', '')}，coupon_discount={locals().get('coupon_discount', '')}，"
                    f"price_with_tax={locals().get('price_with_tax', '')}，remaining_coupon_budget={remaining_coupon_budget}"
                ),
            })

    # 合併 LINE 訊息（所有新訂單 B1+B2...）
    combined_line_message = ""
    try:
        b_nos_for_line = [r["order_no"] for r in new_order_results if r.get("order_no")]
        if len(b_nos_for_line) > 1:
            orders_info = []
            for ono in b_nos_for_line:
                block = _fetch_purchase_block_for_order_no(session, ono)
                lines_b = block.get("lines", [])
                joined_b = "\n".join(lines_b)
                sdate, stime = _parse_service_date_time_loose(joined_b)
                actual_t = _extract_actual_service_time(joined_b)
                p_str, _ = _extract_person_hour_line(joined_b)
                addr_b = _extract_address_line(lines_b)
                fare_b = _extract_fare_line(joined_b) or "0"
                svc_amt = _service_amount_from_block(joined_b, fare_b)
                orders_info.append({
                    "order_no": ono, "service_date": sdate, "period_s": stime,
                    "actual_period": actual_t, "person": p_str,
                    "address": addr_b or address_a,
                    "fare": fare_b, "payway": payway_a,
                    "service_amount": svc_amt, "region": region_a,
                })
            unique_dates = sorted({o["service_date"] for o in orders_info})
            all_same_date = len(unique_dates) == 1
            if all_same_date:
                period_parts = []
                _total_ph_same_date = 0
                for o in orders_info:
                    p_compact = str(o["period_s"] or "").replace(" ", "")
                    p_disp = _format_period_display(p_compact, str(o["person"] or ""))
                    period_parts.append(p_disp)
                    _info_sd = PERIOD_DISPLAY_INFO.get(p_compact)
                    if _info_sd:
                        try:
                            _h_sd = int(float(_info_sd[0].replace("小時", "")))
                            _p_sd = int(str(o["person"] or "0"))
                            _total_ph_same_date += _h_sd * _p_sd
                        except Exception:
                            pass
                combined_period = "＋".join(period_parts)
                if _total_ph_same_date and len(period_parts) > 1:
                    combined_period += f"，共{_total_ph_same_date}人時"
                multi_date = False
            else:
                period_lines = []
                for o in orders_info:
                    d = o["service_date"].replace("-", "/")
                    p_compact = str(o["period_s"] or "").replace(" ", "")
                    p_disp = _format_period_display(p_compact, str(o["person"] or ""))
                    period_lines.append(f"{d} {p_disp}")
                combined_period = "\n".join(period_lines)
                multi_date = True
            total_fare = sum(int(float(o["fare"] or "0")) for o in orders_info)
            amt_parts = [str(o["service_amount"] or "0") for o in orders_info]
            total_amt = sum(int(float(a.replace(",", ""))) for a in amt_parts if a)
            amount_display = "＋".join(amt_parts) + "＝" + str(total_amt) if len(amt_parts) > 1 else str(total_amt)
            first = orders_info[0]
            line_result = {
                "order_no": first["order_no"], "all_order_nos": b_nos_for_line,
                "address": address_a, "date": first["service_date"],
                "period": first["period_s"], "period_s": first["period_s"],
                "actual_period": first["actual_period"], "combined_period": combined_period,
                "multi_date": multi_date, "person": first["person"],
                "service_amount": amount_display, "price_with_tax": str(total_amt),
                "fare": str(total_fare) if total_fare else "0",
                "payway": payway_a, "region": region_a,
                "env_name": env_name, "session": session,
            }
            combined_line_message = build_line_message(line_result)
        elif b_nos_for_line and new_order_results:
            combined_line_message = new_order_results[0].get("line_message", "")
    except Exception as _e_line:
        combined_line_message = f"（合併 LINE 訊息產生失敗：{_e_line}）"

    # 備註文字並自動寫入
    b_nos = [r["order_no"] for r in new_order_results if r.get("order_no")]
    all_nos_str = "+".join([order_no_a] + b_nos)
    combos = list(dict.fromkeys(f"{r['person']}人{r['hour']}小時" for r in new_order_results if r.get("order_no")))
    note_text = note_a = merge_note_text([order_no_a] + b_nos, combos)
    note_a_ok, note_a_msg = _update_merge_notes(session, base_url, order_no_a, note_a)
    for r in new_order_results:
        if r.get("order_no"):
            _update_merge_notes(session, base_url, r["order_no"], note_text)

    # v2026.07.10：比對原訂單A跟新訂單合計是否有差額（客服要求的驗證步驟）
    new_amount_total = sum(int(r.get("price_with_tax", 0)) for r in new_order_results if r.get("order_no"))
    coupon_discount_total = sum(int(r.get("coupon_discount", 0)) for r in new_order_results if r.get("order_no"))
    new_ph = sum(int(r.get("person", 0)) * int(r.get("hour", 0)) for r in new_order_results if r.get("order_no"))
    ph_warning = None
    if service_amount_a_int > 0 and new_amount_total != service_amount_a_int:
        diff_amount = service_amount_a_int - new_amount_total
        ph_warning = (
            f"⚠️ 金額不符：原訂單服務金額 {service_amount_a_int} 元，"
            f"新訂單合計 {new_amount_total} 元（{' + '.join(str(r.get('price_with_tax', 0)) for r in new_order_results if r.get('order_no'))}），"
            f"折價券合計 {coupon_discount_total} 元，"
            f"差額 {abs(diff_amount)} 元（{'缺少' if diff_amount > 0 else '超出'}）。"
            f"請確認是否需要補建新訂單。"
        )

    # v8.73：轉換後有差額 → 直接新增一筆清潔異動（退款或加收）。
    # 有新單建立失敗時不寫，避免金額未定就先記帳。
    change_order_result = None
    fail_n = len([r for r in new_order_results if not r.get("order_no")])
    if b_nos and service_amount_a_int > 0:
        refund_due = max(service_amount_a_int - coupon_discount_total, 0) if new_amount_total < service_amount_a_int else 0
        charge_due = sum(int(r.get("customer_due", 0) or 0) for r in new_order_results if r.get("order_no"))
        if fail_n:
            if refund_due or charge_due:
                change_order_result = {"ok": False, "message": f"有 {fail_n} 筆新訂單建立失敗，金額未定，未新增清潔異動，請補建後手動新增。"}
        else:
            try:
                change_order_result = _append_conversion_change_order(stage1_result, all_nos_str, refund_due, charge_due)
            except Exception as exc:
                change_order_result = {"ok": False, "message": f"新增清潔異動失敗：{exc}，請手動新增。"}

    return {
        "order_no_a": order_no_a,
        "change_order_result": change_order_result,
        "new_order_results": new_order_results,
        "lemon_result_a": lemon_result_a,
        "note": note_text, "note_a": note_a,
        "note_a_ok": note_a_ok, "note_a_msg": note_a_msg,
        "purchase_url_a": f"{base_url}/purchase?orderNo={order_no_a}",
        "all_nos_str": all_nos_str,
        "success_count": len([r for r in new_order_results if r.get("order_no")]),
        "fail_count": len([r for r in new_order_results if not r.get("order_no")]),
        "ph_warning": ph_warning,
        "service_amount_a_display": service_amount_a_int,
        "new_amount_total": new_amount_total,
        "coupon_discount_total": coupon_discount_total,
        "coupon_budget_remaining": remaining_coupon_budget,
        "new_ph": new_ph,
        "person_a_count": person_a,
        "combined_line_message": combined_line_message,
    }


def convert_order_multi(
    env_name, backend_email, backend_password, order_no_a, new_orders, clean_type_id="1",
    allow_auto_lemon_shift=False,
):
    """
    v2026.07.10：保留原本「一次到位」的介面給舊呼叫端相容用，內部直接組合
    stage1 + stage2（畫面已改用分階段版本，見 convert_order_stage1_
    reassign_original / convert_order_stage2_create_new_orders）。
    """
    new_dates = sorted([o.get("date_s", "") for o in new_orders if o.get("date_s")])
    target_date_a = new_dates[0] if new_dates else None
    stage1 = convert_order_stage1_reassign_original(
        env_name, backend_email, backend_password, order_no_a, target_date_a, clean_type_id,
    )
    return convert_order_stage2_create_new_orders(stage1, new_orders)


# =========================================================
# LINE 訊息 & 確認信
# =========================================================

def send_confirmation(order_result):
    session = order_result["session"]
    order_no = order_result["order_no"]
    return send_confirmation_mail(session, order_no)


def build_line_message(order_result):
    # v2026.07.06 修正：原本這裡不管實際訂什麼服務，LINE 訊息一律寫死
    # 「【居家清潔】」。現在改成依 clean_type_id 動態代入正確的服務名稱。
    # 目前確定的對應（跟畫面 CLEAN_TYPE_ID_MAP / orders.py CLEAN_TYPE_MAP 一致）：
    # 1=居家清潔，2=辦公室清潔，3=裝修細清。搬出清潔／搬入清潔目前的 clean_type_id
    # 還沒跟 Jenny 確認過實際數值，先保留在對照表裡用文字 key 備用；如果之後
    # 這兩種服務也會走到這個 LINE 訊息組裝流程，麻煩告訴我對應的 id，我再補上。
    CLEAN_TYPE_NAME_MAP = {
        "1": "居家清潔", "2": "辦公室清潔", "3": "裝修細清",
    }
    service_label = (
        order_result.get("service_label")
        or CLEAN_TYPE_NAME_MAP.get(str(order_result.get("clean_type_id") or ""), "居家清潔")
    )
    payway = order_result["payway"]
    region = order_result["region"]
    date_disp = order_result["date"].replace("-", "/")
    combined_period = str(order_result.get("combined_period", "") or "")
    if combined_period:
        period = combined_period
    else:
        period_raw = str(order_result.get("period_s") or order_result.get("period", "")).replace(" ", "")
        actual_period = str(order_result.get("actual_period", "") or "")
        person_cnt = str(order_result.get("person", "") or "")
        period = _format_period_display(period_raw, person_cnt, display_override=actual_period)
    price = order_result.get("service_amount") or order_result.get("price_with_tax", order_result.get("price"))
    # v8.49：訂單轉換／儲值金補價差用優惠券折抵後，LINE 訊息裡「服務金額」
    # （信用卡）跟「轉帳金額」（ATM）這兩行原本都還是顯示折抵前的原始訂單
    # 金額（例如客付單已用優惠券折掉大半，畫面卻還是要客人匯全額），改成
    # 只要呼叫端有算出 customer_due（折抵後客人實際要付的金額），這兩行都
    # 一律改顯示 customer_due，不再顯示折抵前的原始金額。
    if order_result.get("customer_due") is not None:
        price = order_result.get("customer_due")
    # v8.51：折抵後金額為 0 時（已用優惠券全額折抵完畢），LINE 訊息不該再
    # 顯示信用卡刷卡連結或 ATM 匯款帳號資訊，避免客人誤會還要再付一次錢。
    try:
        fully_covered = float(str(price or "0").replace(",", "")) == 0
    except Exception:
        fully_covered = False
    fare = order_result["fare"]
    address = order_result["address"]
    order_no = order_result["order_no"]
    multi_date = order_result.get("multi_date", False)
    multi_address = order_result.get("multi_address", False)
    if (multi_date or multi_address) and combined_period:
        service_time_line = f"服務時間：\n{period}"
    else:
        service_time_line = f"服務時間 : {date_disp}  {period}"
    # v2026.07.10：訂單轉換／儲值金補價差用的「合併訂單」專用格式，蓋掉上面
    # 一般單筆訂單算出的 service_time_line（訂單編號合併＋另起一行實際服務
    # 時間），由呼叫端組好整段文字傳進來。
    if order_result.get("merged_service_time_line"):
        service_time_line = order_result["merged_service_time_line"]
    standalone_address_line = "" if multi_address else f"服務地址：{address}"
    # v2026.07.10：訂單轉換的合併訂單 LINE 訊息不需要「服務金額」這行
    # （新訂單本身是用優惠券折抵成 0，顯示金額反而容易讓客人誤會），
    # 只有信用卡分支才有獨立的「服務金額」行，ATM 分支本來就是用
    # 「轉帳金額」表示要匯款的金額，跟這裡的服務金額行是兩回事，不受影響。
    show_amount_line = not order_result.get("hide_amount_line", False)
    if show_amount_line:
        amount_line_text = (order_result.get("custom_amount_line") or f"服務金額：{price}（含稅）") + "\n"
    else:
        amount_line_text = ""
    order_last6 = order_no[-6:] if len(order_no) >= 6 else order_no
    try:
        has_fare = float(str(fare or "0").replace(",", "")) != 0
    except Exception:
        has_fare = bool(str(fare or "").strip())
    vip_fare_line = f"車馬費：{fare}\n" if has_fare else ""
    card_fare_line = f"車馬費：{fare}（請現場支付給專員）\n" if has_fare else ""
    taipei_atm_fare_line = f"車馬費：{fare}（請現場支付給專員）\n" if has_fare else ""
    taichung_atm_fare_line = f"\n車馬費:{fare}（請現場支付給專員）" if has_fare else ""
    common_footer = """**當您完成付款後即表示服務已完成預約，
預約完成後，即代表您同意接受檸檬專業清潔公司 服務條款 及 隱私權政策。
請詳閱服務條款及隱私權相關說明 https://www.lemonclean.com.tw/terms
＊若現場溝通時確認無法於服務時間內完成服務需求，會請您排優先順序，以時間內可以完成的區域為主。
＊窗戶獨立於各區域單獨計算，拆紗窗不拆玻璃，含窗溝及窗框及內側，若外側無法安全站立則以手能擦拭範圍為主。
＊夏季天氣炎熱，若情況充許請提供電扇或冷氣供專員使用，謝謝。
＊若超過服務時間，則會以加時費用計算。
若訂購後有上述情事請主動連繫檸檬家事官方LINE@，謝謝。"""
    cancel_policy = """**異動/取消服務注意事項
凡訂單成立付款後，若異動日期或取消服務異動手續費如下
 **工作日不含例假日且以上班時間計之，超過 17:30 算下個工作日。
◎服務日3個工作天前，取消酌收訂單5%手續費。
◎服務日2-3個工作天內，取消或更改酌收訂單30%手續費。
◎服務日1個工作天內，取消或更改酌收訂單50%手續費。"""
    if payway == "儲值金":
        # v8.62：跨日期合併時 period（combined_period）已經是
        # 「日期＋時段」逐行排列，不能再於前方加 date_disp，否則第一筆日期
        # 會重複成「2026/09/15 2026/09/15 ...」。同日合併與單筆維持原格式。
        if multi_date and combined_period:
            stored_value_service_time_line = f"服務時間：\n{period}"
        else:
            stored_value_service_time_line = f"服務時間：{date_disp} {period}"
        return f"""感謝您預約檸檬家事【{service_label}】服務
{stored_value_service_time_line}
{standalone_address_line}

{vip_fare_line}檸檬家事專員會於現場再溝通服務需求，
以於系統估算時間內可以完的服務項目為主。
預約完成後，即代表您同意接受檸檬專業清潔公司 服務條款 及 隱私權政策。
請詳閱服務條款及隱私權相關說明 https://www.lemonclean.com.tw/terms

建議您可以至會員中心》訂單查詢 確認喔
https://www.lemonclean.com.tw/login
帳號：email；密碼：手機號碼
＊即日起本站暫停做防疫調查，為保障客戶及專員安全，若確診請於服務前日主動告知，否則需付異動費喔
若訂購後有上述情事請主動連繫檸檬家事官方LINE@，謝謝。

VIP客戶
◎異動費
VIP若取消/異動服務日期，需於服務日前4個工作天上班時間(不含例假日，17:30後算下個工作日)告知。
若於服務前2-3個工作日告知，則收取每2人1小時異動費200元；
若於服務前1個工日(含服務當天)告知，則收取每2人1小時異動費300元。"""
    if payway == "信用卡":
        all_order_nos = order_result.get("all_order_nos") or [order_no]
        if len(all_order_nos) > 1:
            link_lines = []
            for i, ono in enumerate(all_order_nos, start=1):
                last6 = ono[-6:] if len(ono) >= 6 else ono
                link_lines.append(f"訂單{i}：https://www.lemonclean.com.tw/order/{last6}")
            payment_links = "\n".join(link_lines)
        else:
            payment_links = f"https://www.lemonclean.com.tw/order/{order_last6}"
        if fully_covered:
            deadline_line = "本次費用已由優惠券全額折抵，無需另行付款。"
            payment_block = ""
        else:
            deadline_line = "※麻煩您於『明天 24:00前』完成付款，為保留他人訂購權利，逾期付款訂單將自動取消"
            payment_block = f"""線上刷卡流程:
{payment_links}
登入會員
帳號：email；密碼：手機號碼
在訂單點選付款狀態點選『重新付款』即可

"""
        return f"""感謝您於 檸檬家事 預約【{service_label}】服務！
{service_time_line}
{amount_line_text}{card_fare_line}{standalone_address_line}
{deadline_line}

{common_footer}

{payment_block}{cancel_policy}"""
    if payway == "ATM":
        if region == "台北":
            bank_block = """銀行戶名：檸檬專業清潔有限公司
銀行代碼 台北富邦銀行(012)-松高分行
銀行帳號 7091-2000-3320"""
            extra_note = """*發票於付款完成後24小時之內會開立並寄至Email，屆時麻煩查收或是檢查垃圾郵件。
*匯款完成後再請您提供您的匯款帳號後5碼，以供檸檬家事為您核對帳款。
"""
        else:
            bank_block = """銀行戶名：泳檬有限公司
銀行代碼 台北富邦銀行(012)-營業部
銀行帳號 00200102520512"""
            extra_note = ""
        atm_pay_title = "▲請您依下列匯款帳戶資訊繳費，謝謝！" if region == "台北" else "請您依下列匯款帳戶資訊繳費，謝謝！"
        extra_note_block = f"\n{extra_note}" if extra_note else ""
        if region == "台北":
            service_lines = "\n".join(
                part for part in [service_time_line, taipei_atm_fare_line.rstrip(), standalone_address_line]
                if part
            )
        else:
            service_lines = "\n".join(
                part for part in [service_time_line, standalone_address_line, taichung_atm_fare_line.strip()]
                if part
            )
        if fully_covered:
            atm_deadline_line = "本次費用已由優惠券全額折抵，無需另行匯款。"
            pay_section = ""
            extra_note_block_final = ""
        else:
            atm_deadline_line = "※麻煩您於『明天 24:00前』完成付款，為保留他人訂購權利，逾期付款訂單將自動取消"
            pay_section = f"""{atm_pay_title}
{bank_block}
轉帳金額  {price}元（含營業稅）

"""
            extra_note_block_final = extra_note_block
        return f"""感謝您於 檸檬家事 預約【{service_label}】服務！
{service_lines}
{atm_deadline_line}

{common_footer}

{pay_section}訂單可以登入『會員中心』查詢確認
https://www.lemonclean.com.tw/login
帳號：email；密碼：手機號碼
{extra_note_block_final}
{cancel_policy}"""
    raise Exception(f"未知付款方式: {payway}")


def _extract_stored_value_purchase_info(joined_text):
    """
    v8.19：偵測這張訂單是不是「儲值金購買/儲值」訂單——客人自己買/儲值一筆
    金額本身（用信用卡或ATM付款），跟「使用既有儲值金折抵一般清潔服務」是
    完全不同的兩件事，後者才是 payway == "儲值金" 的情況。
    直接從訂單內容裡「儲值金-台北(儲值金50,000贈購物金2,500)」這段文字解析出
    區域、金額、贈送購物金，不使用寫死的金額對照表，任何金額組合都能正確解析。
    不是儲值金購買訂單時回傳 (None, None, None)。
    """
    m = re.search(r"儲值金[-－]?\s*([\u4e00-\u9fff]+)\s*[（(]\s*儲值金\s*([\d,]+)\s*贈購物金\s*([\d,]+)", joined_text)
    if not m:
        return None, None, None
    region_raw = m.group(1).strip()
    try:
        amount = int(m.group(2).replace(",", ""))
        bonus = int(m.group(3).replace(",", ""))
    except Exception:
        return None, None, None
    return region_raw, amount, bonus


def build_stored_value_purchase_message(order_no, payway, region, amount, bonus):
    """
    v8.19：儲值金「購買/儲值」訂單專用 LINE 訊息範本（信用卡／ATM-台北／
    ATM-台中三種），跟一般清潔服務訂單的 build_line_message 是分開的，因為
    這種訂單沒有服務日期/地址，內容也完全不同。
    amount / bonus 直接來自訂單本身解析出的實際金額，非寫死對照表。
    """
    order_last6 = order_no[-6:] if len(order_no) >= 6 else order_no
    order_link = f"https://www.lemonclean.com.tw/order/{order_last6}"

    if payway == "信用卡":
        return f"""已為您成立儲值金訂單
儲值金額：{amount}元
贈購物金：{bonus}元(自付款日起2年內有效，逾期失效)

＊即日起本站暫停做防疫調查，為保障客戶及專員安全，若確診請於服務前日主動告知，否則需付異動費喔
若訂購後有上述情事請主動連繫檸檬家事官方LINE@，謝謝。

線上刷卡流程:
{order_link}
登入會員
帳號：email；密碼：手機號碼
在訂單點選付款狀態點選『重新付款』即可

付款完成後，即代表您同意接受檸檬專業清潔公司 服務條款 及 隱私權政策 及 VIP政策。
請詳閱服務條款及隱私權相關說明 https://www.lemonclean.com.tw/terms

檸檬家事專員會於現場再溝通服務需求，
以於系統估算時間內可以完的服務項目為主。

VIP客戶
◎異動費
VIP若取消/異動服務日期，需於服務日前4個工作日(不含例假日，17:30算下個工作日)告知。
若於服務前2-3個工作日告知，則收取每2人1小時異動費200元；
若於服務前1個工作日(含服務當天)告知，則收取每2人1小時異動費300元。"""

    if payway == "ATM":
        # v8.20：台北／台中的儲值金購買 ATM 範本結構完全一樣，只有匯款帳戶
        # 資訊不同，改成共用同一個骨架、只換銀行區塊，避免兩份文案各自維護
        # 容易漏改或打錯字。轉帳金額那行的空格數量依各區客服提供的原文保留，
        # 不強制統一。
        if region == "台北":
            bank_block = (
                "銀行戶名：檸檬專業清潔有限公司\n"
                "銀行代碼 台北富邦銀行(012)-松高分行\n"
                "銀行帳號 7091-2000-3320"
            )
            amount_line = f"轉帳金額  {amount}元（含營業稅）"
        elif region == "台中":
            bank_block = (
                "銀行戶名：泳檬有限公司\n"
                "銀行代碼 台北富邦銀行(012)-營業部\n"
                "銀行帳號 00200102520512"
            )
            amount_line = f"轉帳金額  {amount} 元（含營業稅）"
        else:
            bank_block = None
            amount_line = None

        if bank_block:
            return f"""已為您成立儲值金訂單
儲值金額：{amount}元
贈購物金：{bonus}元(自付款日起2年內有效，逾期失效)

＊即日起本站暫停做防疫調查，為保障客戶及專員安全，若確診請於服務前日主動告知，否則需付異動費喔
若訂購後有上述情事請主動連繫檸檬家事官方LINE@，謝謝。

請您依下列匯款帳戶資訊繳費，謝謝！
{bank_block}
{amount_line}

付款完成後，即代表您同意接受檸檬專業清潔公司 服務條款 及 隱私權政策 及 VIP政策。
請詳閱服務條款及隱私權相關說明 https://www.lemonclean.com.tw/terms

檸檬家事專員會於現場再溝通服務需求，
以於系統估算時間內可以完的服務項目為主。

VIP客戶
◎異動費
VIP若取消/異動服務日期，需於服務日前4個工作天上班時間(不含例假日)告知。
若於服務前2-3個工作天告知，則收取每2人1小時異動費200元；
若於服務前1個工作天內(含服務當天)告知，則收取每2人1小時異動費300元。"""

    # 其他區域或付款方式組合，目前沒有現成文案，回傳提示字串並附上解析到的金額，
    # 提醒客服人工確認/補上正確文案，而不是送出格式錯誤的訊息。
    return (
        f"⚠️ 尚未提供「{payway}／{region}」的儲值金訂單專用文案，請人工確認/補上正確文案。\n\n"
        f"訂單編號：{order_no}\n儲值金額：{amount}元\n贈購物金：{bonus}元"
    )


# =========================
# v8.21：儲值金購買自動建單（對應後台 /booking/stored_value「代客預訂-VIP儲值金」頁面）
# =========================
STORED_VALUE_COMPANY_MAP = {"台北": "1", "桃園": "2", "新竹": "3", "台中": "4"}

# 對照後台 /booking/stored_value 頁面「儲值金」下拉選單，金額與贈送購物金
# 一一對應，用於自動判斷贈購物金金額，不用等訂單建立後再回頭解析。
STORED_VALUE_OPTIONS = {
    20000: 800,
    50000: 2500,
    9900: 0,
    17000: 0,
    18900: 0,
    19400: 0,
    36000: 0,
}


def _empty_invoice_info():
    return {
        "invoice_type": "", "carrier_type_id": "", "carrier_info": "",
        "company_title": "", "company_no": "", "donate_code": "",
    }


PROFESSIONAL_CLEANING_LABELS = ["居家清潔", "辦公室清潔", "裝修細清", "大掃除", "搬出清潔", "搬入清潔"]


def _classify_order_block_type(lines):
    """
    v8.23：判斷一張訂單卡片是「VIP購買」「儲值金購買」「專業清潔」還是其他
    （家電清潔/傢俱清潔/整理收納等，不在儲值金購買發票來源的搜尋範圍內）。
    直接鎖定「建立時間」那一行的下一行（也就是購買項目那一行），避免誤抓到
    客服備註/財務備註裡出現的「VIP若取消...」等文字（那些是備註內容，不是
    購買項目）。
    """
    joined = "\n".join(lines)
    m = re.search(r"\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\s*\n\s*([^\n]+)", joined)
    item_line = m.group(1).strip() if m else ""
    if re.search(r"儲值金[-－]", item_line):
        return "stored_value_purchase"
    if "VIP" in item_line:
        return "vip_purchase"
    if any(label in item_line for label in PROFESSIONAL_CLEANING_LABELS):
        return "professional_cleaning"
    return "other"


def _is_paid_block(joined_text):
    """v8.23：只有「付款狀態：已付款」的訂單，才能拿來當付款方式/發票設定的範本。"""
    return bool(re.search(r"付款狀態[：:]\s*已付款", joined_text))


def _parse_invoice_details_from_block(lines):
    """
    v8.21：從訂單卡片文字列表解析發票設定明細，用於「儲值金購買」自動建單時
    沿用會員過去訂單的發票設定。
    """
    for i, line in enumerate(lines):
        if line.startswith("三聯式"):
            company_title = lines[i + 1].strip() if i + 1 < len(lines) else ""
            company_no = lines[i + 2].strip() if i + 2 < len(lines) else ""
            info = _empty_invoice_info()
            info.update({"invoice_type": "3", "company_title": company_title, "company_no": company_no})
            return info
        if line.startswith("二聯式"):
            rest = re.split(r"[：:]", line, maxsplit=1)[-1].strip()
            info = _empty_invoice_info()
            info["invoice_type"] = "2"
            if "會員載具" in rest:
                info["carrier_type_id"] = "1"
            elif "手機載具" in rest:
                info["carrier_type_id"] = "2"
                # v8.30：手機條碼載具本來就是「/」開頭的格式（例如 /HWHMPF6），
                # 送出去的 carrier_info 要保留這個「/」，不能只取後面的字元。
                m = re.search(r"(/\s*[A-Za-z0-9.\-]+)", rest)
                info["carrier_info"] = re.sub(r"\s+", "", m.group(1)) if m else ""
            elif "自然人憑證" in rest:
                info["carrier_type_id"] = "3"
                m = re.search(r"(/\s*[A-Za-z0-9]+)", rest)
                info["carrier_info"] = re.sub(r"\s+", "", m.group(1)) if m else ""
            elif "紙本" in rest:
                info["carrier_type_id"] = "4"
            return info
        if line.startswith("捐贈"):
            m = re.search(r"(\d{4,})", line)
            info = _empty_invoice_info()
            info.update({"invoice_type": "1", "donate_code": m.group(1) if m else "8585"})
            return info
    return _empty_invoice_info()


def _invoice_kwargs_from_info(info, member_email=""):
    """發票設定 dict（_parse_invoice_details_from_block 格式）→ quick_create_order 的發票參數。
    解析不到（或三聯式缺抬頭／統編）回傳 {}，交給原本的預設流程。"""
    info = info or {}
    kind = info.get("invoice_type")
    if kind == "3":
        title, no = str(info.get("company_title") or "").strip(), str(info.get("company_no") or "").strip()
        if not title or not no:
            return {}
        return {"invoice_type_override": "3", "carrier_type_id_override": "1", "carrier_info": "",
                "company_title": title, "company_no": no, "payment_type": "B2B"}
    if kind == "1":
        return {"invoice_type_override": "1", "carrier_type_id_override": "", "carrier_info": "",
                "company_title": "", "company_no": "", "payment_type": "B2C",
                "donate_code_override": str(info.get("donate_code") or "8585")}
    if kind == "2":
        carrier_type = str(info.get("carrier_type_id") or "")
        carrier_info = str(info.get("carrier_info") or "")
        if carrier_type == "1":
            carrier_info = str(member_email or "").strip()
        elif carrier_type in ("2", "3") and not carrier_info:
            return {}
        elif not carrier_type:
            return {}
        return {"invoice_type_override": "2", "carrier_type_id_override": carrier_type,
                "carrier_info": carrier_info, "company_title": "", "company_no": "", "payment_type": "B2C"}
    return {}


def _invoice_kwargs_from_block(lines, member_email=""):
    """訂單卡片的發票設定 → quick_create_order 的發票參數（沿用同一張發票設定）。"""
    return _invoice_kwargs_from_info(_parse_invoice_details_from_block(lines or []), member_email)


_LAST_INVOICE_CACHE = {}


def _last_order_invoice_kwargs(session, phone, member_email=""):
    """舊客成單沒指定發票時，沿用這支電話上一次訂單的發票設定（來源順序同儲值金購買：
    儲值金→VIP→專業清潔，取已付款、付款方式為信用卡／ATM 的最近一筆）。
    查不到或出錯回傳 {}（維持原預設）。10 分鐘內同電話重複使用快取，避免批次每筆都重查。"""
    phone_norm = re.sub(r"\D", "", str(phone or ""))
    if not phone_norm:
        return {}
    cached = _LAST_INVOICE_CACHE.get(phone_norm)
    if cached and time.time() - cached[0] < 600:
        return dict(cached[1])
    try:
        _payway, info, _debug = _find_payway_invoice_source_for_stored_value(session, phone_norm)
        kwargs = _invoice_kwargs_from_info(info, member_email)
    except Exception:
        return {}
    _LAST_INVOICE_CACHE[phone_norm] = (time.time(), kwargs)
    return dict(kwargs)


def _extract_block_created_at(lines):
    """從訂單卡片文字裡取出「建立時間」（YYYY-MM-DD HH:MM:SS），用於比較新舊。"""
    joined = "\n".join(lines)
    m = re.search(r"\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}", joined)
    return m.group(0) if m else ""


def _query_purchase_blocks_by_phone_buy_paid(session, phone_norm, buy_value, label, debug):
    """
    v8.26：直接用後台「購買項目」(buy) + 「付款狀態」(purchase_status=已付款)
    伺服器端篩選查詢，取代原本「只篩電話、查全部訂單再自己分類」的做法。
    原本的做法在訂單量大的客戶身上會踩雷：後台訂單列表預設一頁只有 20 筆，
    如果只用電話篩選（沒有指定購買項目），常下單的客戶很容易一頁就被一般
    清潔訂單佔滿，真正要找的 VIP／儲值金購買訂單被擠到第二頁以後，
    程式只抓第一頁，就會誤判成「查無資料」。
    改用 buy 篩選之後，查詢結果只會有這個類別的訂單，不會被分頁排擠掉。
    buy_value: "vip"=VIP券、"5"=儲值金、"1"=專業清潔（對應後台搜尋表單選項）。
    """
    try:
        params = dict(PURCHASE_FILTER_PARAMS_TEMPLATE)
        params["phone"] = phone_norm
        params["buy"] = buy_value
        params["purchase_status"] = "1"  # 已付款，直接讓後台篩掉未付款/取消/退款的訂單
        resp = session.get(orders.PURCHASE_URL, params=params, headers=HEADERS, allow_redirects=True)
    except Exception as e:
        debug["queries"].append({"label": label, "error": str(e), "count": 0})
        return []
    if resp.status_code != 200:
        debug["queries"].append({"label": label, "http_status": resp.status_code, "count": 0})
        return []
    blocks = extract_order_cards_from_purchase_html(resp.text)
    debug["queries"].append({
        "label": label, "http_status": resp.status_code, "count": len(blocks),
        "order_nos": [b.get("order_no", "") for b in blocks],
    })
    return blocks


def _pick_block_with_real_payway(blocks_sorted_by_recency, debug=None, label=""):
    """
    v8.27：從依時間排序（新到舊）的候選訂單卡片裡，挑出「第一筆付款方式是
    真正 ATM/信用卡」的訂單，跳過付款方式是「儲值金」的訂單。
    「專業清潔」這類一般服務訂單，很可能是用既有儲值金餘額折抵消費（付款
    方式＝儲值金），這種訂單不是真的刷卡/匯款付款，也不會有發票（發票在
    當初儲值購買時就已經開立過了），不能拿來當儲值金購買訂單的付款方式/
    發票範本。如果只挑「最新一筆」，剛好抓到這種儲值金折抵的訂單就會誤判。
    """
    skipped = []
    for block in blocks_sorted_by_recency:
        joined = "\n".join(block.get("lines", []))
        payway = _extract_payway_line(joined)
        if payway in ("信用卡", "ATM"):
            if debug is not None and skipped:
                debug.setdefault("skipped_stored_value_payway", []).extend(
                    [{"label": label, "order_no": o} for o in skipped]
                )
            return block
        skipped.append(block.get("order_no", ""))
    if debug is not None and skipped:
        debug.setdefault("skipped_stored_value_payway", []).extend(
            [{"label": label, "order_no": o} for o in skipped]
        )
    return None


def _find_payway_invoice_source_for_stored_value(session, phone_norm):
    """
    v8.28：依客服指定的優先順序，嚴格依序查詢這支電話用來建立「儲值金購買」
    訂單時應該沿用的付款方式與發票設定（不是把類別混在一起比日期，是一個
    類別完全查不到才換下一個類別）：
    1. 購買項目是「儲值金」、且付款狀態是「已付款」的訂單裡最近一次的那一筆。
    2. 查不到，才查購買項目是「VIP」、且付款狀態是「已付款」的訂單裡最近
       一次的那一筆。
    3. 還是查不到，才查購買項目是「專業清潔」、且付款狀態是「已付款」的
       訂單裡最近一次的那一筆。
    4. 都找不到則回傳空白，交由客服手動確認，不會默默送出錯誤的付款/發票設定。

    每個類別裡都只採用付款方式真的是「信用卡」或「ATM」的訂單（用
    _pick_block_with_real_payway 依時間新到舊挑選，跳過付款方式是「儲值金」
    的訂單——那種是用既有餘額折抵消費，沒有真正付款方式也沒有發票，不能
    拿來當範本；如果該類別裡最新一筆剛好是儲值金折抵，會繼續往下找同類別
    裡次新、且付款方式是信用卡/ATM 的那一筆，而不是直接放棄整個類別）。

    改用後台「購買項目」+「付款狀態」伺服器端篩選直接查（不再自己抓全部
    訂單分類），避免訂單量大的客戶被分頁排擠掉查不到；同時回傳 debug
    資訊（每個類別查了幾筆、有哪些訂單編號、跳過了哪些儲值金折抵的訂單），
    查無資料時可以直接顯示，不用再靠反覆截圖排查。
    """
    debug = {"queries": [], "error": ""}

    def _query_and_pick(buy_value, label):
        blocks = _query_purchase_blocks_by_phone_buy_paid(session, phone_norm, buy_value, f"{label}（已付款）", debug)
        blocks.sort(key=lambda b: _extract_block_created_at(b.get("lines", [])), reverse=True)
        return _pick_block_with_real_payway(blocks, debug=debug, label=label)

    chosen_block = _query_and_pick("5", "儲值金")
    if not chosen_block:
        chosen_block = _query_and_pick("vip", "VIP券")
    if not chosen_block:
        chosen_block = _query_and_pick("1", "專業清潔")

    if not chosen_block:
        return {"payway": ""}, _empty_invoice_info(), debug

    joined = "\n".join(chosen_block.get("lines", []))
    payway = _extract_payway_line(joined)
    invoice_info = _parse_invoice_details_from_block(chosen_block.get("lines", []))
    debug["chosen_order_no"] = chosen_block.get("order_no", "")
    return {"payway": payway}, invoice_info, debug


def _fetch_latest_stored_value_order_no(session, phone_norm, amount):
    """
    v8.21：建立儲值金購買訂單後，回查這支電話最新一筆對應金額的訂單編號。
    """
    try:
        params = dict(PURCHASE_FILTER_PARAMS_TEMPLATE)
        params["phone"] = phone_norm
        resp = session.get(orders.PURCHASE_URL, params=params, headers=HEADERS, allow_redirects=True)
    except Exception:
        return None
    if resp.status_code != 200:
        return None
    for block in extract_order_cards_from_purchase_html(resp.text):
        joined = "\n".join(block.get("lines", []))
        _region, _amount, _bonus = _extract_stored_value_purchase_info(joined)
        if _amount == int(amount):
            return block.get("order_no")
    return None


def create_stored_value_purchase_order(
    env_name, backend_email, backend_password, phone, stored_value_amount,
    region, frequency="1", notice="",
):
    """
    v8.21：新增「儲值金購買」自動建單功能，對應後台 /booking/stored_value
    （代客預訂-VIP儲值金）頁面。

    region: "台北"/"桃園"/"新竹"/"台中"——對應登入帳號所屬地區（登入哪個地區
    的後台帳號，就用哪個地區，不用另外選）。

    付款方式/發票資訊依客服指定的優先順序自動判斷：
    1. 這支電話最近一次 VIP 購買或儲值金購買訂單的設定。
    2. 都找不到才用最近一次一般服務訂單的設定。
    3. 都找不到就不會自動送出（need_manual_confirm=True），交由客服人工確認
       付款方式與發票後，至後台手動建立這筆訂單。

    成功建立後會嘗試用 build_stored_value_purchase_message 產生對應的 LINE
    通知訊息（信用卡／ATM-台北／ATM-台中，其餘地區目前沒有現成文案）。
    """
    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗，請確認帳號密碼")

    company_id = STORED_VALUE_COMPANY_MAP.get(region, "")
    if not company_id:
        raise Exception(f"未知地區：{region}")

    resp = session.get(f"{base_url}/booking/stored_value", headers=HEADERS, allow_redirects=True)
    if resp.status_code != 200:
        raise Exception(f"無法開啟儲值金購買頁面：HTTP {resp.status_code}")
    soup = BeautifulSoup(resp.text, "html.parser")
    token_input = soup.find("input", {"name": "_token"})
    token = token_input.get("value", "").strip() if token_input else ""
    if not token:
        raise Exception("無法取得 _token")

    phone_norm = normalize_phone(phone)
    member_payload = get_member(session, phone_norm, token, "0")
    if not member_payload:
        raise Exception(f"會員不存在：{phone_norm}，請確認手機號碼")
    member = member_payload.get("member", {})
    member_id = member.get("member_id", "")
    if not member_id:
        raise Exception("查詢會員成功但缺少 member_id")

    payway_source, invoice_source, search_debug = _find_payway_invoice_source_for_stored_value(session, phone_norm)
    payway_map = {"信用卡": "1", "ATM": "2"}
    payway_code = payway_map.get(payway_source.get("payway", ""), "")

    if not payway_code or not invoice_source.get("invoice_type"):
        return {
            "success": False,
            "need_manual_confirm": True,
            "phone": phone_norm, "member_id": member_id,
            "stored_value_amount": stored_value_amount,
            "region": region,
            "message": (
                "查無此會員過去 VIP／儲值金／一般服務訂單可用的付款方式或發票設定，"
                "請人工確認付款方式與發票後，至後台手動建立這筆儲值金訂單。"
            ),
            "search_debug": search_debug,
            "session": session, "env_name": env_name,
        }

    post_data = {
        "_token": token,
        "storedValue": str(stored_value_amount),
        "phone": phone_norm,
        "memberId": str(member_id),
        # v8.29：後台表單裡「會員姓名/會員帳號/市內電話」雖然是唯讀欄位，
        # 但仍然是 name="name"/"email"/"tel" 的 input，送出表單時一樣會帶上；
        # 之前漏加這幾個欄位，導致建出來的儲值金購買訂單完全沒有姓名/Email。
        "name": member.get("name", "") or "",
        "email": member.get("email", "") or "",
        "tel": member.get("tel", "") or "",
        "companyId": company_id,
        "frequency": str(frequency),
        "notice": notice or "",
        "memoFinance": member.get("memo_finance", "") or "",
        "payway": payway_code,
        "invoice_type": invoice_source["invoice_type"],
    }
    if invoice_source["invoice_type"] == "1":
        post_data["donate_code"] = invoice_source.get("donate_code") or "8585"
    elif invoice_source["invoice_type"] == "2":
        carrier_type_id = invoice_source.get("carrier_type_id", "")
        carrier_info = invoice_source.get("carrier_info", "")
        if carrier_type_id == "1" and not carrier_info:
            carrier_info = member.get("email", "") or ""
        post_data["carrier_type_id"] = carrier_type_id
        post_data["carrier_info"] = carrier_info
    elif invoice_source["invoice_type"] == "3":
        post_data["company_title"] = invoice_source.get("company_title", "")
        post_data["company_no"] = invoice_source.get("company_no", "")

    resp2 = session.post(f"{base_url}/booking/stored_value", data=post_data, headers=HEADERS, allow_redirects=True)
    if resp2.status_code not in (200, 302):
        raise Exception(f"建立儲值金訂單失敗：HTTP {resp2.status_code}")

    time.sleep(1.5)
    order_no = _fetch_latest_stored_value_order_no(session, phone_norm, stored_value_amount)
    bonus = STORED_VALUE_OPTIONS.get(int(stored_value_amount), 0)

    line_message = ""
    if order_no:
        line_message = build_stored_value_purchase_message(
            order_no, payway_source.get("payway", ""), region, int(stored_value_amount), bonus,
        )

    return {
        "success": True,
        "order_no": order_no, "phone": phone_norm, "member_id": member_id,
        "stored_value_amount": int(stored_value_amount), "bonus": bonus,
        "payway": payway_source.get("payway", ""),
        "invoice_type": invoice_source.get("invoice_type", ""),
        "carrier_type_id": invoice_source.get("carrier_type_id", ""),
        "carrier_info": invoice_source.get("carrier_info", ""),
        "company_title": invoice_source.get("company_title", ""),
        "company_no": invoice_source.get("company_no", ""),
        "region": region, "company_id": company_id,
        "line_message": line_message,
        "search_debug": search_debug,
        "env_name": env_name, "session": session,
    }


_WEEKDAY_ZH = ["一", "二", "三", "四", "五", "六", "日"]


def fetch_rating_next_appointments(env_name, backend_email, backend_password, date_s, date_e, max_pages=30):
    """
    v2026.07.07 新功能：整理「預約下次服務」名單。
    查詢 /rating（評價管理）在指定評價日期區間內、有勾選「預約下次服務」的評價，
    針對每一筆有填「預約下一次服務時間」的評價，再回頭查詢被評價的那筆訂單本身
    （訂單編號），抓出電話/地址/服務日期時間/服務人數，組出：
    評價日期／姓名／電話／地址／預約下次日期／預約下次時間／服務日期及時間／服務人數
    這一整排資訊，供客服彙整「下次要主動聯繫/確認」的名單。
    """
    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗，請確認帳號密碼")

    # v2026.07.07 修正：後台 /rating 的 date_e 篩選似乎是用「當天 00:00:00」
    # 去比對評價的完整時間戳記，導致迄日當天稍晚時間評價的紀錄（例如
    # 2026-07-06 09:44:14）被排除在外，等於實際上少抓了迄日當天的資料。
    # 這裡改成送給後台的 date_e 多加一天當緩衝，抓到的資料再用本地端解析
    # 出來的實際評價日期，重新過濾回使用者真正要的日期區間，避免因為這個
    # 緩衝多抓到超出範圍的資料。
    _query_date_e = date_e
    if date_e:
        try:
            _y, _m, _d = [int(x) for x in date_e.split("-")]
            _query_date_e = (date(_y, _m, _d) + timedelta(days=1)).strftime("%Y-%m-%d")
        except Exception:
            _query_date_e = date_e

    rows = []
    for page in range(1, max_pages + 1):
        resp = session.get(
            f"{base_url}/rating",
            params={"date_s": date_s or "", "date_e": _query_date_e or "", "next_time": "on", "page": page},
            headers=HEADERS, allow_redirects=True,
        )
        if resp.status_code != 200:
            break
        soup = BeautifulSoup(resp.text, "html.parser")
        table = soup.find("table")
        if not table:
            break
        trs = table.find("tbody").find_all("tr") if table.find("tbody") else []
        if not trs:
            break
        for tr in trs:
            cells = tr.find_all("td")
            if len(cells) < 3:
                continue
            name_cell, content_cell, date_cell = cells[0], cells[1], cells[2]
            name_link = name_cell.find("a", href=re.compile(r"/member\?keyword="))
            order_link = name_cell.find("a", href=re.compile(r"/purchase\?keyword="))
            name = name_link.get_text(strip=True) if name_link else ""
            order_no = order_link.get_text(strip=True) if order_link else ""
            rating_date_text = date_cell.get_text(strip=True)
            rating_date = rating_date_text.split(" ")[0] if rating_date_text else ""

            # 因為送給後台的 date_e 多加了一天緩衝，這裡要用實際評價日期
            # 把超出使用者原本要求範圍的紀錄擋掉，避免多抓到隔天的資料。
            if date_s and rating_date and rating_date < date_s:
                continue
            if date_e and rating_date and rating_date > date_e:
                continue

            content_text = content_cell.get_text(" ", strip=True)
            m = re.search(r"預約下一次服務時間[：:]\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}-\d{2}:\d{2})", content_text)
            if not m or not order_no:
                continue
            next_date, next_time = m.group(1), m.group(2)
            rows.append({
                "rating_date": rating_date, "rating_datetime_full": rating_date_text,
                "name": name, "order_no": order_no,
                "next_date": next_date, "next_time": next_time,
            })
        if len(trs) < 15:
            break

    # v2026.07.07：畫面要求「依評價日期排序，愈新在愈下方」，改成用完整的
    # 評價時間戳記（含時分秒）由舊到新排序，而不是只用日期（同一天會有
    # 多筆，只比日期排不出正確順序）。
    rows.sort(key=lambda r: r["rating_datetime_full"])

    results = []
    for row in rows:
        try:
            block = _fetch_purchase_block_for_order_no(session, row["order_no"])
            lines = block.get("lines", [])
            joined = "\n".join(lines)
            address = _extract_address_line(lines)
            phone = _extract_phone_from_block_lines(lines)
            service_date, service_time = _parse_service_date_time_loose(joined)
            person, _ = _extract_person_hour_line(joined)
            if not person:
                person = _count_staff_from_lines(lines)
            weekday = ""
            if service_date:
                try:
                    y, mo, d = [int(x) for x in service_date.split("-")]
                    weekday = _WEEKDAY_ZH[date(y, mo, d).weekday()]
                except Exception:
                    weekday = ""
            service_dt_display = (
                f"{service_date} ({weekday}) {service_time}" if service_date else "（查無服務日期）"
            )
            try:
                line_url = _fetch_line_url_for_order_no(session, row["order_no"])
            except Exception:
                line_url = ""
            results.append({
                "評價日期": row["rating_date"], "姓名": row["name"], "電話": phone,
                "地址": address, "預約下次日期": row["next_date"], "預約下次時間": row["next_time"],
                "服務日期及時間": service_dt_display, "服務人數": f"{person}人" if person else "",
                "訂單編號": row["order_no"], "LINE": line_url,
                "評價時間": row["rating_datetime_full"],
            })
        except Exception as e:
            results.append({
                "評價日期": row["rating_date"], "姓名": row["name"], "電話": "",
                "地址": "", "預約下次日期": row["next_date"], "預約下次時間": row["next_time"],
                "服務日期及時間": f"⚠️ 查詢訂單失敗：{e}", "服務人數": "",
                "訂單編號": row["order_no"], "LINE": "",
                "評價時間": row["rating_datetime_full"],
            })
    return results


def build_line_message_from_order_no(env_name, backend_email, backend_password, order_no, fallback_region="台北"):
    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗，請確認帳號密碼")
    block = _fetch_purchase_block_for_order_no(session, order_no)
    lines = block.get("lines", [])
    joined = "\n".join(lines)

    # v8.19：先判斷是不是「儲值金購買」訂單——這種訂單沒有服務日期/地址，
    # 走專用範本，不套用一般清潔服務訂單需要服務日期/地址/金額的檢查。
    _sv_region, _sv_amount, _sv_bonus = _extract_stored_value_purchase_info(joined)
    if _sv_amount is not None:
        sv_payway = _extract_payway_line(joined)
        if not sv_payway:
            raise Exception(f"訂單 {order_no} 無法判斷付款方式（信用卡/ATM），請至後台確認。")
        sv_message = build_stored_value_purchase_message(order_no, sv_payway, _sv_region, _sv_amount, _sv_bonus)
        sv_result = {
            "order_no": block["order_no"], "all_order_nos": [block["order_no"]],
            "payway": sv_payway, "region": _sv_region or fallback_region,
            "is_stored_value_purchase": True,
            "stored_value_amount": _sv_amount, "stored_value_bonus": _sv_bonus,
            "phone": _extract_phone_from_block_lines(lines),
            "env_name": env_name, "session": session,
            "source_url": f"{base_url}/purchase?orderNo={block['order_no']}",
        }
        return sv_result, sv_message

    service_date, service_time = _parse_service_date_time_loose(joined)
    actual_time = _extract_actual_service_time(joined)
    person_extracted, _ = _extract_person_hour_line(joined)
    if not person_extracted:
        person_extracted = _count_staff_from_lines(lines)
    address = _extract_address_line(lines)
    fare = _extract_fare_line(joined) or "0"
    payway = _extract_payway_line(joined)
    region = get_region_by_address(address, ACCOUNTS) or fallback_region
    service_amount = _service_amount_from_block(joined, fare)
    if not service_date or not service_time:
        raise Exception(f"訂單 {order_no} 缺少服務日期或時段，無法產生通知")
    if not address:
        raise Exception(f"訂單 {order_no} 缺少服務地址，無法產生通知")
    if not payway:
        raise Exception(f"訂單 {order_no} 無法判斷付款方式（信用卡/ATM/儲值金），請至後台確認。")
    if payway != "儲值金" and not service_amount:
        raise Exception(f"訂單 {order_no} 缺少服務金額，無法產生通知")
    result = {
        "order_no": block["order_no"], "all_order_nos": [block["order_no"]],
        "address": address, "date": service_date, "period": service_time,
        "period_s": service_time, "actual_period": actual_time, "combined_period": "",
        "person": person_extracted, "service_amount": service_amount,
        "price_with_tax": service_amount, "fare": fare, "payway": payway,
        "region": region, "service_label": _extract_service_type_label(lines),
        "phone": _extract_phone_from_block_lines(lines),
        "env_name": env_name, "session": session,
        "source_url": f"{base_url}/purchase?orderNo={block['order_no']}",
    }
    return result, build_line_message(result)


def prepare_notification_session(env_name, backend_email, backend_password):
    """建立一次可重複使用的通知查詢工作階段，避免每位客戶重新登入。"""
    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗，請確認帳號密碼")
    return session


def _line_urls_from_purchase_html(raw_html):
    result = {}
    soup = BeautifulSoup(raw_html, "html.parser")
    for tr in soup.find_all("tr"):
        match = re.search(orders.ORDER_NO_REGEX, tr.get_text(" ", strip=True))
        if not match:
            continue
        link = tr.find("a", href=re.compile(r"chat\.line\.biz"))
        if link:
            result[match.group(0)] = str(link.get("href") or "").strip()
    return result


def prefetch_purchase_blocks(session, clean_date_s, clean_date_e, max_pages=100, page_size=20):
    """依服務日期區間一次列出後台訂單卡片（每頁 20 筆），回傳 {訂單編號: 卡片}。

    取代逐張用訂單編號查詢；清單與單張查詢是同一個後台頁面，卡片內容相同。
    清單以外的訂單（例如日期已改到區間外）由呼叫端逐張補查。
    """
    blocks = {}
    for page in range(1, max_pages + 1):
        params = dict(PURCHASE_FILTER_PARAMS_TEMPLATE)
        params.update({"clean_date_s": clean_date_s, "clean_date_e": clean_date_e, "p_board": "on", "page": str(page)})
        params.pop("purchase_status", None)
        resp = session.get(orders.PURCHASE_URL, params=params, headers=HEADERS, allow_redirects=True)
        if resp.status_code != 200:
            break
        cards = extract_order_cards_from_purchase_html(resp.text)
        line_urls = _line_urls_from_purchase_html(resp.text)
        added = 0
        for card in cards:
            order_no = card.get("order_no")
            if order_no and order_no not in blocks:
                card["line_url"] = line_urls.get(order_no, "")
                blocks[order_no] = card
                added += 1
        if len(cards) < page_size or not added:
            break
    return blocks


def _purchase_block(session, order_no, block_cache=None):
    cached = (block_cache or {}).get(str(order_no or "").strip())
    return cached if cached else _fetch_purchase_block_for_order_no(session, order_no)


def extra_orders_for_group(group, block_cache, known_order_nos=()):
    """後台區間清單中，同客人（電話或姓名）同地址、但工作表沒有的有效訂單。"""
    address = re.sub(r"\s+", "", str(group.get("address") or ""))
    phone = re.sub(r"\D", "", str(group.get("phone") or ""))
    name = str(group.get("name") or "").strip()
    service = str(group.get("service") or "").strip()
    known = {str(no).strip() for no in known_order_nos or ()} | {str(no).strip() for no in group.get("order_nos") or ()}
    extras = []
    if not address:
        return extras
    for order_no, block in (block_cache or {}).items():
        if order_no in known:
            continue
        lines = block.get("lines", [])
        if orders.card_payment_status(lines) in orders.VOID_PAYMENT_STATUS:
            continue
        if re.sub(r"\s+", "", _extract_address_line(lines) or "") != address:
            continue
        card_service = _extract_service_type_label(lines) or ""
        if service and card_service and service not in card_service and card_service not in service:
            continue
        card_phone = re.sub(r"\D", "", _extract_phone_from_block_lines(lines) or "")
        same_customer = (phone and card_phone == phone) or (not phone and name and name in "\n".join(lines))
        if not same_customer:
            continue
        service_date, service_time = _parse_service_date_time_loose("\n".join(lines))
        if service_date:
            extras.append({"order_no": order_no, "service_date": service_date, "period_s": service_time})
    return sorted(extras, key=lambda item: (item["service_date"], str(item["period_s"])))


def build_combined_line_message_from_order_nos(env_name, backend_email, backend_password, order_nos, fallback_region="台北", session=None, block_cache=None):
    base_url = _configure_environment(env_name)
    session = session or prepare_notification_session(env_name, backend_email, backend_password)
    orders_info = []
    for ono in order_nos:
        block = _purchase_block(session, ono, block_cache)
        lines = block.get("lines", [])
        joined = "\n".join(lines)
        # v8.19：儲值金購買訂單沒有服務日期/地址，性質跟一般清潔服務訂單完全
        # 不同，不適合合併在一起產生訊息，直接擋下並提示改用單筆查詢。
        _sv_region_chk, _sv_amount_chk, _sv_bonus_chk = _extract_stored_value_purchase_info(joined)
        if _sv_amount_chk is not None:
            raise Exception(f"訂單 {ono} 是儲值金購買訂單，沒有服務日期/地址，不適合合併，請改用單筆訂單編號查詢。")
        service_date, service_time = _parse_service_date_time_loose(joined)
        actual_time = _extract_actual_service_time(joined)
        person_extracted, hour_extracted = _extract_person_hour_line(joined)
        if not person_extracted:
            person_extracted = _count_staff_from_lines(lines)
        address = _extract_address_line(lines)
        fare = _extract_fare_line(joined) or "0"
        payway = _extract_payway_line(joined)
        service_amount = _service_amount_from_block(joined, fare)
        region = get_region_by_address(address, ACCOUNTS) or fallback_region
        if not service_date or not service_time:
            raise Exception(f"訂單 {ono} 缺少服務日期或時段，無法合併")
        if not address:
            raise Exception(f"訂單 {ono} 缺少服務地址，無法合併")
        if not payway:
            raise Exception(f"訂單 {ono} 無法判斷付款方式，請至後台確認")
        email_match = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", joined)
        orders_info.append({"order_no": ono, "service_date": service_date, "period_s": service_time, "actual_period": actual_time, "person": person_extracted, "address": address, "fare": fare, "payway": payway, "service_amount": service_amount, "region": region, "service_label": _extract_service_type_label(lines), "phone": _extract_phone_from_block_lines(lines), "email": email_match.group(0) if email_match else "", "line_url": block.get("line_url", "")})
        # 改期跨大掃除期間（或平日↔假日）時，金額常常忘了跟著改；在通知時提醒。
        try:
            # 服務金額設定只適用居家清潔；水洗等其他服務不檢查
            _warning = (period_price_mismatch(service_date, person_extracted, hour_extracted, service_amount, period=actual_time or service_time)
                        if _extract_service_type_label(lines) == "居家清潔" else None)
        except Exception:
            _warning = None
        orders_info[-1]["price_warning"] = f"{ono} {_warning}" if _warning else ""
    payways = {o["payway"] for o in orders_info if o["payway"]}
    if len(payways) > 1:
        raise Exception(f"合併的訂單付款方式不同（{', '.join(payways)}），請分開輸入分別產生通知。")
    # v2026.07.06：跟付款方式一樣，合併多筆訂單時服務類型也可能不同
    # （例如一筆居家清潔一筆辦公室清潔），不能只沿用第一筆的服務類型，
    # 否則訊息裡的服務名稱可能跟其中一筆訂單實際的服務不符。
    service_labels = {o["service_label"] for o in orders_info if o["service_label"]}
    if len(service_labels) > 1:
        raise Exception(f"合併的訂單服務類型不同（{', '.join(service_labels)}），請分開輸入分別產生通知。")
    unique_dates = sorted({o["service_date"] for o in orders_info})
    all_same_date = len(unique_dates) == 1
    normalized_addresses = {
        re.sub(r"\s+", "", str(o.get("address") or "")) for o in orders_info
    }
    multi_address = len(normalized_addresses) > 1
    if multi_address:
        period_lines = []
        for o in orders_info:
            d = o["service_date"].replace("-", "/")
            p_str = _format_period_display(str(o["period_s"] or "").replace(" ", ""), str(o["person"] or ""), display_override=str(o["actual_period"] or "").replace(" ", ""))
            period_lines.extend([f"{d} {p_str}", o["address"]])
        combined_period = "\n".join(period_lines)
        multi_date = not all_same_date
    elif all_same_date:
        combined_period = _build_combined_period_display([{"period_s": o["period_s"], "actual_period": o["actual_period"], "person": o["person"]} for o in orders_info])
        multi_date = False
    else:
        period_lines = []
        for o in orders_info:
            d = o["service_date"].replace("-", "/")
            p_str = _format_period_display(str(o["period_s"] or "").replace(" ", ""), str(o["person"] or ""), display_override=str(o["actual_period"] or "").replace(" ", ""))
            period_lines.append(f"{d} {p_str}")
        combined_period = "\n".join(period_lines)
        multi_date = True
    amount_parts = []
    total_amount = 0
    for o in orders_info:
        try:
            v = int(str(o["service_amount"] or "0").replace(",", ""))
            amount_parts.append(str(v))
            total_amount += v
        except Exception:
            pass
    amount_display = "＋".join(amount_parts) + "＝" + str(total_amount) if len(amount_parts) > 1 else (str(total_amount) if total_amount else "")
    total_fare = 0
    for o in orders_info:
        try:
            total_fare += int(str(o["fare"] or "0").replace(",", ""))
        except Exception:
            pass
    first = orders_info[0]
    line_url = next((o["line_url"] for o in orders_info if o.get("line_url")), "")
    result = {
        "order_no": first["order_no"], "all_order_nos": order_nos,
        "address": first["address"], "date": first["service_date"],
        "period": first["period_s"], "period_s": first["period_s"],
        "actual_period": first["actual_period"], "combined_period": combined_period,
        "multi_date": multi_date, "multi_address": multi_address, "person": first["person"],
        "service_amount": amount_display, "price_with_tax": str(total_amount),
        "fare": str(total_fare) if total_fare else "0", "payway": first["payway"],
        "region": first["region"], "service_label": first["service_label"],
        "phone": next((o["phone"] for o in orders_info if o.get("phone")), ""),
        "email": next((o["email"] for o in orders_info if o.get("email")), ""),
        "line_url": line_url,
        "orders_info": orders_info,
        "price_warnings": [o["price_warning"] for o in orders_info if o.get("price_warning")],
        "env_name": env_name, "session": session,
        "source_url": f"{base_url}/purchase?orderNo={first['order_no']}",
    }
    return result, build_line_message(result)


def build_many_combined_line_messages(env_name, backend_email, backend_password, groups, max_workers=4, progress_callback=None,
                                     block_cache=None, known_order_nos=None):
    """平行產生多組通知；每個工作執行緒只登入一次後台。

    block_cache：prefetch_purchase_blocks 的結果，有就不逐張查後台。
    known_order_nos：工作表已有的訂單編號；有給時會在結果加上 extra_orders（後台多出的訂單）。
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import threading
    local = threading.local()
    groups = list(groups or [])

    def worker(index, group):
        if not getattr(local, "session", None):
            local.session = prepare_notification_session(env_name, backend_email, backend_password)
        result, text = build_combined_line_message_from_order_nos(
            env_name, backend_email, backend_password, group.get("order_nos") or [], session=local.session,
            block_cache=block_cache,
        )
        if known_order_nos is not None and block_cache:
            result["extra_orders"] = extra_orders_for_group(group, block_cache, known_order_nos)
        return index, group, result, text

    output = [None] * len(groups)
    with ThreadPoolExecutor(max_workers=min(max(int(max_workers or 1), 1), 4, max(len(groups), 1))) as executor:
        futures = {executor.submit(worker, index, group): (index, group) for index, group in enumerate(groups)}
        completed = 0
        for future in as_completed(futures):
            index, group = futures[future]
            label = "、".join(group.get("order_nos") or [])
            try:
                _, _, result, message = future.result()
                output[index] = {"order_no": label, "group": group, "result": result, "text": message, "error": None}
            except Exception as exc:
                output[index] = {"order_no": label, "group": group, "result": None, "text": "", "error": str(exc)}
            completed += 1
            if progress_callback:
                progress_callback(completed, len(groups), label)
    return output


# =========================================================
# 需求搜尋 / 其他工具
# =========================================================





def build_equivalent_plans(person, hour):
    try:
        base_person = int(person)
        base_hour = int(float(hour))
    except Exception:
        base_person, base_hour = 2, 4
    total_person_hours = base_person * base_hour
    candidates = [(base_person, base_hour)]
    for p in range(1, 5):
        if p == base_person:
            continue
        if total_person_hours % p != 0:
            continue
        h = total_person_hours // p
        if 2 <= h <= 8:
            candidates.append((p, h))
    seen = set()
    plans = []
    for p, h in candidates:
        key = (p, h)
        if key in seen:
            continue
        seen.add(key)
        plans.append({"person": p, "hour": h, "total_person_hours": total_person_hours})
    return plans


def search_available_service_dates(
    env_name, payway, lookup_result, address, clean_type_id, start_date,
    days=30, day_type="不限", time_preference="不限", plans=None,
    periods=None, period_hours=None, max_results=30,
):
    if isinstance(start_date, datetime):
        cursor = start_date.date()
    elif isinstance(start_date, date):
        cursor = start_date
    else:
        cursor = datetime.strptime(str(start_date), "%Y-%m-%d").date()
    periods = periods or ["08:30-12:30", "09:00-11:00", "09:00-12:00", "14:00-16:00", "14:00-17:00", "14:00-18:00", "09:00-16:00", "09:00-18:00"]
    period_hours = period_hours or {"08:30-12:30": 4, "09:00-11:00": 2, "09:00-12:00": 3, "14:00-16:00": 2, "14:00-17:00": 3, "14:00-18:00": 4, "09:00-16:00": 6, "09:00-18:00": 8}
    periods = _filter_periods_by_preference(periods, time_preference)
    plans = plans or build_equivalent_plans(2, 4)
    results = []
    for offset in range(int(days)):
        d = cursor + timedelta(days=offset)
        if not _is_target_day(d, day_type):
            continue
        date_s = d.strftime("%Y-%m-%d")
        for plan in plans:
            target_hour = int(plan.get("hour") or 0)
            target_periods = [p for p in periods if int(period_hours.get(p, 0)) == target_hour]
            if not target_periods:
                continue
            rows = quick_check_available_slots(
                env_name=env_name, payway=payway, lookup_result=lookup_result,
                address=address, clean_type_id=clean_type_id, date_s=date_s,
                hour=target_hour, person=plan.get("person"),
                periods=target_periods, period_hours=period_hours,
            )
            for row in rows:
                if not row.get("available"):
                    continue
                results.append({"date": date_s, "period": row.get("period"), "person": plan.get("person"), "hour": target_hour, "total_person_hours": plan.get("total_person_hours"), "staff": row.get("staff", "")})
                if len(results) >= int(max_results):
                    return results
    return results


def get_stored_value(env_name, backend_email, backend_password, phone, clean_type_id="1"):
    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗")
    page = session.get(f"{base_url}/booking/stored_value_routine", headers=HEADERS, allow_redirects=True)
    token_m = re.search(r'<meta name="csrf-token" content="([^"]+)"', page.text)
    csrf = token_m.group(1) if token_m else ""
    ajax = session.post(f"{base_url}/ajax/get_member", data={"phone": str(phone).strip(), "_token": csrf, "clean_type_id": str(clean_type_id)}, headers={**HEADERS, "X-Requested-With": "XMLHttpRequest"}, allow_redirects=True)
    try:
        data = ajax.json()
    except Exception:
        raise ValueError("會員儲值金（含購物金）查詢失敗")
    if data.get("return_code") == "0000":
        sv = int(account_balance(data))
        member = data.get("member", {})
        return sv, member
    raise ValueError("會員儲值金（含購物金）查詢失敗")






def calc_stored_value_plan(sv, new_service_price=None, day_type="平日", total_person_hours=None, zero_total_stored_order=True, service_date=None):
    import math
    sv = int(float(sv or 0))
    if load_config()["enabled"] and service_date is None:
        raise ValueError("自訂價格需提供服務日期")
    unit_price = service_unit_price(service_date, customer_tier("existing", sv)) if service_date else (700 if day_type == "週末" else 600)
    try:
        ph = int(float(total_person_hours or 0))
    except Exception:
        ph = 0
    if ph > 0:
        n = ph
        dummy_price = unit_price * ph
    else:
        n = math.ceil(sv / unit_price) if sv > 0 else 1
        dummy_price = n * unit_price
    coupon_a = max(dummy_price - sv, 0)
    coupon_b = sv
    customer_pays = (new_service_price - sv) if new_service_price else None
    return {"unit_price": unit_price, "dummy_price": dummy_price, "coupon_a": coupon_a, "coupon_b": coupon_b, "customer_pays": customer_pays, "n": n, "total_person_hours": ph or n, "stored_value_applied": min(sv, dummy_price), "stored_order_total_after_coupon": max(dummy_price - coupon_a - sv, 0), "zero_total_stored_order": bool(zero_total_stored_order)}


def _invoice_payload(
    invoice_mode, member_email="", mobile_carrier="", company_title="", company_no="",
    donate_code="8585",
):
    mode = str(invoice_mode or "會員載具").strip()
    if mode in ("捐贈", "捐贈發票"):
        if not str(donate_code or "").strip():
            raise Exception("捐贈發票需填寫捐贈碼")
        return {"invoice_type_override": "1", "carrier_type_id_override": "", "carrier_info": "", "company_title": "", "company_no": "", "donate_code_override": str(donate_code).strip(), "payment_type": "B2C"}
    if mode == "手機載具":
        if not str(mobile_carrier or "").strip().startswith("/"):
            raise Exception("手機載具需以 / 開頭")
        return {"invoice_type_override": "2", "carrier_type_id_override": "2", "carrier_info": str(mobile_carrier).strip(), "company_title": "", "company_no": "", "payment_type": "B2C"}
    if mode == "三聯式":
        if not str(company_title or "").strip() or not str(company_no or "").strip():
            raise Exception("三聯式發票需填寫抬頭與統編")
        return {"invoice_type_override": "3", "carrier_type_id_override": "1", "carrier_info": "", "company_title": str(company_title).strip(), "company_no": str(company_no).strip(), "payment_type": "B2B"}
    if mode in ("紙本", "索取實體紙本"):
        return {"invoice_type_override": "2", "carrier_type_id_override": "4", "carrier_info": "", "company_title": "", "company_no": "", "payment_type": "B2C"}
    if not str(member_email or "").strip():
        raise Exception("會員載具需有 Email")
    return {"invoice_type_override": "2", "carrier_type_id_override": "1", "carrier_info": str(member_email or "").strip(), "company_title": "", "company_no": "", "payment_type": "B2C"}


def _stored_value_makeup_context(
    env_name, backend_email, backend_password, phone, clean_type_id, service_date,
    period_s, hour, person, address="", region="", coupon_prefix_base="",
    coupon_valid_days=60, balance_override=None, allow_zero_balance=False,
):
    day_type = _day_type_from_date(service_date)
    if balance_override not in (None, ""):
        sv = int(float(balance_override))
    else:
        sv, _ = get_stored_value(env_name, backend_email, backend_password, phone, clean_type_id)
    sv = max(sv, 0)
    try:
        total_ph = int(float(person)) * int(float(hour))
    except Exception:
        total_ph = 0
    plan = calc_stored_value_plan(sv, None, day_type=day_type, total_person_hours=total_ph, zero_total_stored_order=True, service_date=service_date)
    lookup = quick_lookup_member(env_name, backend_email, backend_password, phone, clean_type_id)
    member_payload = lookup.get("member_payload")
    if not member_payload:
        raise Exception(f"電話 {phone} 查無會員資料")
    member = member_payload.get("member", {}) or {}
    addr_list = member.get("memberAddressList", []) or []
    selected_address = address or (addr_list[0].get("address", "") if addr_list else "")
    if not selected_address:
        raise Exception("會員沒有可用服務地址，請先至後台補地址")
    selected_region = region or get_region_by_address(selected_address, ACCOUNTS) or "台北"
    today_str = date.today().strftime("%Y-%m-%d")
    date_e = (date.today() + timedelta(days=int(coupon_valid_days))).strftime("%Y-%m-%d")
    suffix = str(coupon_prefix_base or phone)[-4:]
    return {"balance": sv, "plan": plan, "lookup": lookup, "member": member, "address": selected_address, "region": selected_region, "day_type": day_type, "today_str": today_str, "date_e": date_e, "prefix_a": _coupon_prefix(selected_region, f"svA{suffix}"), "prefix_b": _coupon_prefix(selected_region, f"svB{suffix}")}


def stored_value_makeup_create_stored_order(
    env_name, backend_email, backend_password, phone, clean_type_id, service_date, period_s,
    hour, person, address="", region="", coupon_prefix_base="", coupon_valid_days=60,
    allow_auto_lemon_shift=False,
):
    ctx = _stored_value_makeup_context(env_name, backend_email, backend_password, phone, clean_type_id, service_date, period_s, hour, person, address, region, coupon_prefix_base, coupon_valid_days)
    if ctx['balance'] <= 0:
        return {
            'stage': 'stored_order', 'balance': 0, 'plan': ctx['plan'], 'day_type': ctx['day_type'],
            'stored_order': {}, 'coupon_a': {}, 'skipped_stored_order': True,
            'lemon_result': {'success': True, 'message': '餘額為0，略過儲值金清零單；第二段按非VIP金額建立客付單。'},
            'address': ctx['address'], 'region': ctx['region'], 'phone': phone,
            'clean_type_id': clean_type_id, 'service_date': service_date, 'period_s': period_s,
            'hour': str(hour), 'person': str(person), 'coupon_prefix_base': coupon_prefix_base or phone,
            'coupon_valid_days': coupon_valid_days,
        }
    regions = [ctx["region"]] if ctx.get("region") else list(COUPON_COMPANY_ID_MAP.keys())
    services = ["居家清潔", "裝修細清"]
    coupon_a = {}

    def _make_coupon_a():
        # 步驟 10：查到班表時段後才建立優惠券A，查無時段不留下沒用到的券。
        coupon_a.update(create_coupon(env_name, backend_email, backend_password, title=_coupon_title(ctx["member"], "", phone, ctx["plan"]["coupon_a"]), discount=ctx["plan"]["coupon_a"], date_s=ctx["today_str"], date_e=ctx["date_e"], prefix=ctx["prefix_a"], piece="1", regions=regions, service_items=services) or {})
        return coupon_a.get("coupon_code") or coupon_a.get("coupon_prefix") or ctx["prefix_a"]

    stored_order = quick_create_order(env_name=env_name, payway="儲值金", region=ctx["region"], lookup_result=ctx["lookup"], address=ctx["address"], clean_type_id=clean_type_id, date_s=service_date, period_s=period_s, hour=str(hour), person=str(person), discount_code=_make_coupon_a, pricing_balance=ctx["balance"], allow_auto_lemon_shift=bool(allow_auto_lemon_shift))
    # 儲值金清零單一律要換成檸檬人（與訂單轉換第一段相同）：排班頁沒有檸檬人時，
    # 先到專員班表補檸檬人班再換；只補檸檬人，不動其他客人已配班專員。
    lemon_result = assign_lemon_cleaners_to_order(session=stored_order["session"], base_url=_configure_environment(env_name), order_no_a=stored_order["order_no"], service_date=service_date, period_s=period_s, person_count=str(person), allow_auto_lemon_shift=True)
    # 合併備註在第二段建立客付單後才寫（兩張單號都有了）。
    note = ""
    return {"stage": "stored_order", "balance": ctx["balance"], "plan": ctx["plan"], "day_type": ctx["day_type"], "coupon_a": coupon_a, "stored_order": stored_order, "lemon_result": lemon_result, "note": note, "address": ctx["address"], "region": ctx["region"], "phone": phone, "clean_type_id": clean_type_id, "service_date": service_date, "period_s": period_s, "hour": str(hour), "person": str(person), "coupon_prefix_base": coupon_prefix_base or phone, "coupon_valid_days": coupon_valid_days}


def stored_value_makeup_retry_lemon(env_name, backend_email, backend_password, stored_stage):
    """第一段儲值金單已成立但未換成檸檬人時，重新換檸檬人（會先補檸檬人班）。"""
    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗")
    return assign_lemon_cleaners_to_order(
        session=session, base_url=base_url,
        order_no_a=stored_stage["stored_order"]["order_no"],
        service_date=stored_stage["service_date"], period_s=stored_stage["period_s"],
        person_count=str(stored_stage["person"]), allow_auto_lemon_shift=True,
    )


def stored_value_makeup_create_paid_order(
    env_name, backend_email, backend_password, phone, clean_type_id, service_date, period_s,
    hour, person, customer_payway="ATM", invoice_mode="會員載具", mobile_carrier="",
    company_title="", company_no="", address="", region="", coupon_prefix_base="",
    coupon_valid_days=60, stored_order_no="", balance_override=None,
    allow_auto_lemon_shift=False,
):
    ctx = _stored_value_makeup_context(env_name, backend_email, backend_password, phone, clean_type_id, service_date, period_s, hour, person, address, region, coupon_prefix_base, coupon_valid_days, balance_override=balance_override)
    if balance_override not in (None, ""):
        ctx["balance"] = max(int(float(balance_override)), 0)
        ctx["plan"]["coupon_b"] = ctx["balance"]
    regions = [ctx["region"]] if ctx.get("region") else list(COUPON_COMPANY_ID_MAP.keys())
    services = ["居家清潔", "裝修細清"]
    coupon_b = {}

    def _make_coupon_b():
        # 步驟 10：查到班表時段後才建立優惠券B。
        if ctx["balance"] <= 0:
            return ""
        coupon_b.update(create_coupon(env_name, backend_email, backend_password, title=_coupon_title(ctx["member"], stored_order_no, phone, ctx["plan"]["coupon_b"]), discount=ctx["plan"]["coupon_b"], date_s=ctx["today_str"], date_e=ctx["date_e"], prefix=ctx["prefix_b"], piece="1", regions=regions, service_items=services) or {})
        return coupon_b.get("coupon_code") or coupon_b.get("coupon_prefix") or ctx["prefix_b"]

    invoice = _invoice_payload(invoice_mode, member_email=ctx["member"].get("email") or "", mobile_carrier=mobile_carrier, company_title=company_title, company_no=company_no)
    # 年節期間（大掃除 PART1／PART2）補差價單總金額一律以一般客計價。
    paid_tier = makeup_paid_tier(service_date, ctx["balance"])
    paid_order = quick_create_order(env_name=env_name, payway=customer_payway, region=ctx["region"], lookup_result=ctx["lookup"], address=ctx["address"], clean_type_id=clean_type_id, date_s=service_date, period_s=period_s, hour=str(hour), person=str(person), discount_code=_make_coupon_b, pricing_balance=ctx["balance"], pricing_tier=paid_tier, allow_auto_lemon_shift=bool(allow_auto_lemon_shift), **invoice)
    note = ""
    if stored_order_no:
        note = merge_note_text([stored_order_no, paid_order["order_no"]], [f"{person}人{hour}小時"])
        for _ono in (stored_order_no, paid_order["order_no"]):
            _update_merge_notes(paid_order["session"], _configure_environment(env_name), _ono, note)
    service_due, mark_paid_ok, mark_paid_msg, invoice_note_ok, invoice_note_msg = settle_zero_due_order(paid_order["session"], _configure_environment(env_name), paid_order["order_no"])

    # v2026.07.10：LINE 訊息改成「儲值金歸零訂單＋補價差訂單 合併訂單」的
    # 格式，另起一行顯示補價差訂單真正的服務時間；服務金額這行要顯示（跟
    # 訂單轉換不同），並註明已扣除多少儲值金餘額。
    _new_period_disp = _format_period_display(str(period_s).replace(" ", ""), str(person))
    if stored_order_no:
        paid_order["merged_service_time_line"] = (
            f"服務時間 : {stored_order_no}＋{paid_order['order_no']}  合併訂單\n"
            f"                      實際服務時間：{str(service_date).replace('-', '/')} {_new_period_disp}"
        )
    _paid_amount = service_due
    paid_order["custom_amount_line"] = f"服務金額：{_paid_amount}（含稅，已扣除儲值金餘額${ctx['balance']}）"
    paid_order["hide_amount_line"] = False
    paid_order["customer_due"] = service_due

    return {
        "stage": "paid_order", "balance": ctx["balance"], "plan": ctx["plan"], "day_type": ctx["day_type"],
        "coupon_b": coupon_b, "paid_order": paid_order, "note": note,
        "line_message": build_line_message(paid_order), "address": ctx["address"], "region": ctx["region"],
        "stored_order_no": stored_order_no,
        "mark_paid_ok": mark_paid_ok, "mark_paid_msg": mark_paid_msg,
        "invoice_note_ok": invoice_note_ok, "invoice_note_msg": invoice_note_msg,
    }


def stored_value_makeup_convert(
    env_name, backend_email, backend_password, phone, clean_type_id, service_date, period_s,
    hour, person, day_type="", customer_payway="ATM", invoice_mode="會員載具",
    mobile_carrier="", company_title="", company_no="", address="", region="",
    coupon_prefix_base="", coupon_valid_days=60,
):
    first = stored_value_makeup_create_stored_order(env_name, backend_email, backend_password, phone, clean_type_id, service_date, period_s, hour, person, address, region, coupon_prefix_base, coupon_valid_days)
    second = stored_value_makeup_create_paid_order(env_name, backend_email, backend_password, phone, clean_type_id, service_date, period_s, hour, person, customer_payway, invoice_mode, mobile_carrier, company_title, company_no, first["address"], first["region"], coupon_prefix_base, coupon_valid_days, stored_order_no=first["stored_order"].get("order_no", ""), balance_override=first["balance"])
    note = first.get("note", "") + "\n" + second.get("note", "")
    return {"balance": first["balance"], "plan": first["plan"], "day_type": first["day_type"], "coupon_a": first.get("coupon_a"), "coupon_b": second.get("coupon_b"), "stored_order": first.get("stored_order"), "paid_order": second.get("paid_order"), "lemon_result": first.get("lemon_result"), "note": note, "line_message": second.get("line_message"), "address": first["address"], "region": first["region"]}


def parse_new_customer_order_text(raw_text):
    text = str(raw_text or "").strip()
    result = {"name": "", "phone": "", "email": "", "address": "", "ping": "", "payway": "", "invoice_type": "", "invoice_title": "", "tax_id": "", "carrier": "", "requirement": "", "note": ""}
    if not text:
        return result

    def clean_value(value):
        return str(value or "").strip().strip("：:").strip()

    normalized = text.replace("：", ":")
    lines = [line.strip() for line in normalized.splitlines() if line.strip()]
    label_map = [
        ("name", ["訂購人姓名", "姓名", "客人姓名"]),
        ("phone", ["訂購人電話", "電話", "手機", "客人電話"]),
        ("email", ["訂購人Email", "訂購人email", "Email", "email", "信箱"]),
        ("address", ["服務地址", "地址"]),
        ("ping", ["室內坪數", "坪數"]),
        ("payway", ["付款方式"]),
        ("invoice_type", ["發票載具", "發票方式", "載具類型", "發票"]),
        ("invoice_title", ["發票抬頭", "公司抬頭", "抬頭", "買受人"]),
        ("tax_id", ["統一編號", "統編", "公司統編", "買受人統編"]),
        ("carrier", ["載具號碼", "載碼", "載具", "統編資訊"]),
        ("requirement", ["服務需求", "需求", "服務條件"]),
    ]
    consumed = set()
    for idx, line in enumerate(lines):
        compact_line = line.replace(" ", "")
        for key, labels in label_map:
            for label in labels:
                compact_label = label.replace(" ", "")
                if compact_line.startswith(compact_label + ":"):
                    result[key] = clean_value(line.split(":", 1)[1])
                    consumed.add(idx)
                    break
                if compact_line == compact_label and idx + 1 < len(lines):
                    result[key] = clean_value(lines[idx + 1])
                    consumed.add(idx)
                    consumed.add(idx + 1)
                    break
            if idx in consumed:
                break
    if not result["carrier"]:
        for idx, line in enumerate(lines):
            value = line.strip()
            if re.match(r"^/[A-Za-z0-9.+-]{6,}$", value):
                result["carrier"] = value
                consumed.add(idx)
                break
    if not result["email"]:
        m = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
        if m:
            result["email"] = m.group(0)
    if not result["phone"]:
        m = re.search(r"(?:\+?886[-\s]?)?0?9[\d\-\s]{8,12}", text)
        if m:
            result["phone"] = normalize_phone(m.group(0))
    if result.get("phone"):
        result["phone"] = normalize_phone(result["phone"])
    requirement_patterns = [r"(平日|週末|假日|不限).*(\d+)\s*人\s*(\d+(?:\.\d+)?)\s*小時", r"(\d+)\s*人\s*(\d+(?:\.\d+)?)\s*小時"]
    if not result["requirement"]:
        for idx, line in enumerate(lines):
            if idx in consumed:
                continue
            if any(re.search(pattern, line) for pattern in requirement_patterns):
                result["requirement"] = line.strip()
                consumed.add(idx)
                break
    if not result["tax_id"]:
        tax_matches = re.findall(r"(?<!\d)\d{8}(?!\d)", text)
        if tax_matches:
            result["tax_id"] = tax_matches[0]
    notes = [line for idx, line in enumerate(lines) if idx not in consumed]
    result["note"] = "\n".join(notes).strip()
    return result


def ping_code_from_value(ping_value, clean_type_id="1", default="4"):
    """坪數（數字）→ 後台 ping 代號；換算規則統一在 shared.cleaning_pattern.ping_code。"""
    try:
        if ping_value is None or float(ping_value) <= 0:
            return default
    except (TypeError, ValueError):
        return default
    return cleaning_pattern.ping_code(ping_value, clean_type_id)


def parse_new_customer_text(text):
    """
    v8.12：從客人提供的文字拆解出建單所需欄位，支援兩種格式：
      1. 有標籤格式：「訂購人姓名：XXX」「電話：09...」「Email：...」等
         （標籤與冒號之間允許有空白，例如「室內坪數 :45」）。
      2. 無標籤格式：一行一個欄位，依序為姓名/電話/Email/地址/坪數/付款方式/備註，
         不論有沒有「訂購人姓名：」這類標籤，都要能辨識出對應欄位。
    付款方式：
      - 支援「付款方式：信用卡 / 轉帳匯款 擇一　轉帳」這種列出選項＋客人實際填寫
        答案的格式，取「擇一」之後客人實際填寫的答案，而非誤判成說明文字列出的
        所有選項。
      - 完全判斷不出來時，payway 回傳空字串，並將 need_ask_payway 設為 True，
        呼叫端（畫面）必須請客服手動選擇，不可默默預設成信用卡。
    發票載具/統編：
      - 偵測不到明確的手機載具或統編（例如只有說明文字，沒有實際填寫的值）時，
        carrier 與 company_no 皆回傳空字串；呼叫端（quick_create_new_customer_order）
        本來就會在兩者皆空時預設走「會員載具（email）」，符合「發票載具若未填
        則用會員載具」的需求，這裡不需要額外處理。
    回傳 dict：name, phone, email, address, ping, payway, carrier, company_title,
              company_no, need_lookup_title, need_ask_payway
    """
    import re as _re
    result = {}
    raw_text = str(text or "")
    lines_all = [l.strip() for l in raw_text.splitlines() if l.strip()]

    def _find(patterns, text):
        for p in patterns:
            m = _re.search(p, text, _re.IGNORECASE)
            if m:
                return m.group(1).strip()
        return ""

    # ---------- 姓名（有標籤） ----------
    result["name"] = _find([
        r"(?:訂購人)?姓名\s*[：:]\s*(.+)",
    ], raw_text)

    # ---------- 電話 ----------
    _raw_phone = _find([
        r"(?:訂購人)?電話\s*[：:]\s*([\d\-\s]+)",
        r"手機\s*[：:]\s*([\d\-\s]+)",
    ], raw_text)
    if not _raw_phone:
        _phone_m = _re.search(r"(?:\+?886[-\s]?)?0?9\d{2}[-\s]?\d{3}[-\s]?\d{3}", raw_text)
        if _phone_m:
            _raw_phone = _phone_m.group(0)
    result["phone"] = normalize_phone(_raw_phone) if _raw_phone else ""

    # ---------- Email ----------
    result["email"] = _find([
        r"(?:訂購人)?[Ee]mail\s*[：:]\s*(\S+)",
        r"[Ee]-mail\s*[：:]\s*(\S+)",
        r"信箱\s*[：:]\s*(\S+)",
    ], raw_text)
    if not result["email"]:
        _email_m = _re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", raw_text)
        if _email_m:
            result["email"] = _email_m.group(0)

    # ---------- 地址 ----------
    _addr_lines = []
    for _line in raw_text.splitlines():
        _line = _line.strip()
        if _re.match(r"服務地址\s*[：:]", _line) or _re.match(r"地址\s*[：:]", _line):
            _addr_val = _re.sub(r"^(服務)?地址\s*[：:]\s*", "", _line).strip()
            if _addr_val:
                _addr_lines.append(_addr_val)
    if _addr_lines:
        result["address"] = _addr_lines[0]
    else:
        # 無標籤格式：掃描各行，找出符合台灣地址型態的行
        _addr_pattern = r"(台|臺|新北|桃園|台中|臺中|台南|臺南|高雄|基隆|新竹|嘉義|苗栗|彰化|南投|雲林|屏東|宜蘭|花蓮|台東|臺東|澎湖|金門|連江).*(市|縣).*(區|鄉|鎮|市)"
        _addr_found = ""
        for _line in lines_all:
            if _re.search(_addr_pattern, _line):
                _addr_found = _line
                break
        result["address"] = _addr_found

    # ---------- 坪數 → ping 代號 ----------
    _ping_raw = _find([
        r"(?:室內)?坪數\s*[：:]\s*(.+)",
    ], raw_text)
    if not _ping_raw:
        # 無標籤格式：找一行是純數字（1~3位，代表坪數）或「約XX坪」格式
        for _line in lines_all:
            if _re.fullmatch(r"\d{1,3}", _line):
                _ping_raw = _line
                break
            _ping_m = _re.match(r"^(?:約)?(\d{1,3})\s*坪$", _line)
            if _ping_m:
                _ping_raw = _ping_m.group(1)
                break
    # 後台代號：1=10以下 2=11~20 3=20以下(僅辦公室) 4=21~40 5=41~60 6=61~80 7=81以上。
    # 這裡先依居家換算；建單時會再依服務類別（辦公室）用 ping_number 重算。
    ping = "4"
    result["ping_number"] = None
    if _ping_raw:
        nums = _re.findall(r"\d+", _ping_raw)
        if nums:
            n = max(int(x) for x in nums[:2])  # 「31-40」取上限
            result["ping_number"] = n
            ping = cleaning_pattern.ping_code(n, "1")
    result["ping"] = ping
    result["ping_value"] = result["ping_number"]  # 舊名稱相容

    # ---------- 付款方式 ----------
    _payway_raw = _find([r"付款方式\s*[：:]\s*(.+)"], raw_text) or ""
    if not _payway_raw:
        # 無標籤格式：找一行本身就是付款方式關鍵字（例如單獨一行「轉帳」）
        for _line in lines_all:
            if _re.fullmatch(r"(信用卡|ATM|atm|轉帳|匯款|轉帳匯款|現金|刷卡)", _line):
                _payway_raw = _line
                break

    def _resolve_payway(raw_value):
        raw_value = str(raw_value or "").strip()
        if not raw_value:
            return ""
        # 若文字中有「擇一」等提示字樣，優先取其後的內容（客人實際填寫的答案），
        # 避免把說明文字裡列出的所有選項都誤判成答案。
        _after_marker = raw_value
        for _marker in ("擇一", "請選擇", "請勾選", "->", "→"):
            if _marker in raw_value:
                _after_marker = raw_value.split(_marker)[-1]
                break
        _has_card = bool(_re.search(r"信用卡|刷卡", _after_marker))
        _has_atm = bool(_re.search(r"ATM|atm|轉帳|匯款|現金", _after_marker))
        if _has_card and not _has_atm:
            return "信用卡"
        if _has_atm and not _has_card:
            return "ATM"
        return ""  # 兩者都有或都沒有 → 無法判斷，視為未填

    result["payway"] = _resolve_payway(_payway_raw)
    # v8.12：付款方式判斷不出來時，標記旗標讓呼叫端請客服手動選擇，不可默默預設。
    result["need_ask_payway"] = not bool(result["payway"])

    # ---------- 發票（載具 / 統編） ----------
    _invoice_raw = _find([r"發票[^：:]*\s*[：:]\s*(.+)"], raw_text) or ""

    # 手機載具（格式：/開頭，5-8碼英數字，可能有空格或括號）
    _carrier_m = _re.search(r"(/[\.\-A-Z0-9]{5,8})", (_invoice_raw + " " + raw_text).upper())
    result["carrier"] = _carrier_m.group(1) if _carrier_m else ""

    # 統編（8位數字）
    _tax_m = _re.search(r"統一編號\s*[：:]*\s*(\d{8})", raw_text) or _re.search(r"(\d{8})", _invoice_raw)
    # 若發票載具欄位本身就是8位數字，也當作統編
    _carrier_str = _invoice_raw.strip()
    if not _tax_m and _re.fullmatch(r"\d{8}", _carrier_str):
        result["company_no"] = _carrier_str
        result["carrier"] = ""
    elif _tax_m:
        result["company_no"] = _tax_m.group(1)
    else:
        result["company_no"] = ""

    # 公司抬頭（先從文字找，若無則需呼叫統編查詢 API）
    _title_m = _re.search(r"(?:公司抬頭|抬頭)\s*[：:]*\s*(.+?)(?:及|與|統|$)", _invoice_raw + " " + raw_text)
    result["company_title"] = _title_m.group(1).strip() if _title_m else ""

    # 有統編但無抬頭 → 旗標，讓呼叫方去查抬頭
    result["need_lookup_title"] = bool(result.get("company_no") and not result.get("company_title"))

    # 捐贈／紙本發票；捐贈碼沒寫時由後台預設捐贈碼帶入
    result["invoice_mode"] = ""
    result["donate_code"] = ""
    if "捐贈" in _invoice_raw:
        result["invoice_mode"] = "捐贈"
        _donate_m = _re.search(r"(\d{3,7})", _invoice_raw)
        result["donate_code"] = _donate_m.group(1) if _donate_m else ""
        result["carrier"] = ""
        result["company_no"] = ""
    elif "紙本" in _invoice_raw:
        result["invoice_mode"] = "紙本"
        result["carrier"] = ""

    result["discount_code"] = _find([r"(?:優惠代碼|優惠碼|折扣碼)\s*[：:]\s*(\S+)"], raw_text) or ""

    # ---------- 姓名 fallback（無標籤格式）----------
    # 排除掉已辨識為電話/Email/地址/坪數/付款方式的行，以及看起來像「標籤：內容」的行，
    # 剩下第一個非空行視為姓名。
    if not result["name"]:
        _phone_digits = _re.sub(r"\D", "", result.get("phone", ""))
        for _line in lines_all:
            _line_digits = _re.sub(r"\D", "", _line)
            _is_phone_line = bool(_phone_digits) and len(_line_digits) >= 9 and _phone_digits in _line_digits
            _is_email_line = bool(result.get("email")) and result["email"] in _line
            _is_address_line = bool(result.get("address")) and result["address"] in _line
            _is_ping_line = bool(_re.fullmatch(r"\d{1,3}", _line)) or bool(_re.match(r"^(?:約)?\d{1,3}\s*坪$", _line))
            _is_payway_line = bool(_re.fullmatch(r"(信用卡|ATM|atm|轉帳|匯款|轉帳匯款|現金|刷卡)", _line))
            _is_label_line = bool(_re.match(r"^[\u4e00-\u9fffA-Za-z0-9（）()\s]{1,10}[：:]", _line))
            if _is_phone_line or _is_email_line or _is_address_line or _is_ping_line or _is_payway_line or _is_label_line:
                continue
            result["name"] = _line
            break

    return result


def _is_valid_tax_id(tax_id):
    """台灣統一編號檢查碼（含 2023 起的 5 的倍數新規則）。"""
    tax_id = str(tax_id or "").strip()
    if not (len(tax_id) == 8 and tax_id.isdigit()):
        return False
    weights = [1, 2, 1, 2, 1, 2, 4, 1]
    products = [int(d) * w for d, w in zip(tax_id, weights)]
    total = sum(p // 10 + p % 10 for p in products)
    if total % 5 == 0:
        return True
    # 第 7 碼為 7 時，該位乘積兩位數相加後可取 0 或 1
    return tax_id[6] == "7" and (total + 1) % 5 == 0


def _lookup_registered_company_title(tax_id):
    """
    查經濟部公司登記、商業登記。回傳 (抬頭, 錯誤訊息)。
    查無時 API 回 HTTP 200 + 空白內容，視為查無而非錯誤。
    """
    endpoints = [
        ("公司登記", "5F64D864-61CB-4D0D-8AD9-492047CC1EA6", "Company_Name"),
        ("商業登記", "236EE382-4942-41A9-BD03-CA0709025E7C", "Business_Name"),
    ]
    errors = []
    for label, api_id, name_key in endpoints:
        try:
            resp = requests.get(
                f"https://data.gcis.nat.gov.tw/od/data/api/{api_id}",
                params={"$format": "json", "$filter": f"Business_Accounting_NO eq {tax_id}", "$top": 1},
                timeout=8,
                verify=False,
            )
            body = (resp.text or "").strip()
            if resp.status_code != 200:
                errors.append(f"{label} HTTP {resp.status_code}")
                continue
            if not body:
                continue  # 查無
            data = resp.json()
            if isinstance(data, list) and data:
                title = str(data[0].get(name_key) or data[0].get("Company_Name") or "").strip()
                if title:
                    return title, ""
        except Exception as e:
            errors.append(f"{label} {e}")
    return "", "；".join(errors)


def quick_create_new_customer_order(env_name, backend_email, backend_password, customer, allow_auto_lemon_shift=False):
    """
    新客建單：完整模擬後台 /booking/single 表單送出流程。
    customer dict 必填：name, phone, email, address, payway, clean_type_id,
                        date_s, period_s, hour, person
    選填：ping, service_type, carrier, company_title, company_no, tel, line
    """
    required = ["name", "phone", "email", "address", "payway", "clean_type_id",
                "date_s", "period_s", "hour", "person"]
    missing = [k for k in required if not str((customer or {}).get(k, "")).strip()]
    if missing:
        raise Exception("新客資料不足，請補齊：" + "、".join(missing))

    base_url = _configure_environment(env_name)
    session = requests.Session()
    if not login(session, backend_email, backend_password):
        raise Exception("後台登入失敗")

    phone = normalize_phone(str(customer["phone"]).strip())
    name = str(customer["name"]).strip()
    email = str(customer["email"]).strip()
    tel = str(customer.get("tel", "")).strip()
    line = str(customer.get("line", "")).strip()
    address = str(customer["address"]).strip()
    # 成單保留使用者輸入的地址，不自動補猜或改寫（移植 orders-system 34d40d2）。
    address_parts = _split_booking_address(address)
    _assert_address_region_resolved(address_parts, address, context="新客地址")
    address_for_lookup = address_parts["full"]
    address_for_submit = address_parts["detail"]
    payway = str(customer["payway"]).strip()
    clean_type_id = str(customer["clean_type_id"]).strip()
    date_s = str(customer["date_s"]).strip()
    period_s = str(customer["period_s"]).strip()
    hour = str(customer["hour"]).strip()
    person = str(customer["person"]).strip()
    ping = str(customer.get("ping", "4")).strip()
    service_type = str(customer.get("service_type", "")).strip()
    carrier = str(customer.get("carrier", "")).strip()
    company_no = str(customer.get("company_no", "")).strip()
    company_title = str(customer.get("company_title", "")).strip()

    # 有統編 → 先驗檢查碼，再查經濟部公司／商業登記取正式抬頭。
    # 學校、機關、協會、基金會等不在經濟部登記（API 回空白，不是錯誤），
    # 這時改用貼上資料中的抬頭；兩者都沒有才擋住建單。
    if company_no:
        if not _is_valid_tax_id(company_no):
            raise Exception(f"統編 {company_no} 檢查碼不正確，請確認統編，建單已停止")
        _registry_title, _lookup_error = _lookup_registered_company_title(company_no)
        if _registry_title:
            company_title = _registry_title
        elif not company_title:
            if _lookup_error:
                raise Exception(f"統編 {company_no} 查詢經濟部登記失敗（{_lookup_error}），且未填發票抬頭，建單已停止")
            raise Exception(
                f"統編 {company_no} 不在經濟部公司／商業登記（學校、機關、協會等屬此類），"
                "請在貼上資料中填入發票抬頭，建單已停止"
            )

    # 其他選填欄位
    memo = str(customer.get("memo", "")).strip()        # 客人備註
    notice = str(customer.get("notice", "")).strip()    # 客服備註
    actual_time = str(customer.get("actual_time", "")).strip()  # 簡訊實際服務時間

    # payway: 信用卡=1, ATM=2（與 PAYWAY_MAP 一致）
    if "信用卡" in payway or payway == "1":
        payway_code = "1"
    elif "ATM" in payway or "匯款" in payway or "轉帳" in payway or payway == "2":
        payway_code = "2"
    else:
        payway_code = "1"  # 預設信用卡

    # 發票設定
    invoice_mode = str(customer.get("invoice_mode", "")).strip()
    donate_code = str(customer.get("donate_code", "")).strip() or "8585"
    discount_code = str(customer.get("discount_code", "")).strip()
    if invoice_mode in ("捐贈", "捐贈發票", "紙本", "索取實體紙本"):
        _inv = _invoice_payload(invoice_mode, donate_code=donate_code)
        invoice_type = _inv["invoice_type_override"]
        carrier_type_id = _inv["carrier_type_id_override"]
        carrier_info = ""
        company_no = company_title = ""
    elif company_no:
        # 有統編 → 三聯式發票
        invoice_type = "3"
        carrier_type_id = "1"
        carrier_info = email
    elif carrier and carrier.startswith("/"):
        # 手機載具
        invoice_type = "2"
        carrier_type_id = "2"
        carrier_info = carrier
    else:
        # 預設二聯式會員載具（email）
        invoice_type = "2"
        carrier_type_id = "1"
        carrier_info = email

    # Step 1: 取 CSRF token 和 is_backend（登入者ID）
    booking_page = session.get(f"{base_url}/booking/single", headers=HEADERS, allow_redirects=True)
    token_m = re.search(r'<meta name="csrf-token" content="([^"]+)"', booking_page.text)
    csrf = token_m.group(1) if token_m else ""
    if not csrf:
        raise Exception("無法取得 CSRF token")

    # 取 is_backend（後台員工ID，藏在頁面 JS 裡）
    backend_id_m = re.search(r"is_backend[^0-9]*([0-9]+)", booking_page.text)
    is_backend = backend_id_m.group(1) if backend_id_m else ""

    # Step 2: 查會員或建立會員
    # v2026.07.06：原本這裡如果查到會員就直接沿用，完全沒有告知客服「這支電話
    # 其實已經是舊客會員」，導致客服可能誤把舊客當新客處理（例如漏看舊客歷史
    # 訂單/地址、用新客話術溝通等）。現在查到既有會員時記錄下來，並把姓名/
    # Email 放進回傳結果的警示欄位，讓客服在畫面上能直接看到提醒。
    member_payload = get_member(session, phone, csrf, clean_type_id)
    existing_member_name = ""
    existing_member_email = ""
    is_existing_member = bool(member_payload)
    if is_existing_member:
        _existing_member_info = member_payload.get("member", {}) or {}
        existing_member_name = str(_existing_member_info.get("name") or "").strip()
        existing_member_email = str(_existing_member_info.get("email") or "").strip()
    if not member_payload:
        # 建立新會員
        create_resp = session.post(
            f"{base_url}/ajax/create_member",
            data={"name": name, "phone": phone, "tel": tel, "email": email, "_token": csrf},
            headers={**HEADERS, "X-Requested-With": "XMLHttpRequest"},
        )
        try:
            cdata = create_resp.json()
        except Exception:
            raise Exception(f"建立會員失敗：{create_resp.text[:200]}")
        if str(cdata.get("err_no", "")) != "0":
            raise Exception(f"建立會員失敗：{cdata.get('description', '未知')}")
        member_payload = get_member(session, phone, csrf, clean_type_id)
        if not member_payload:
            raise Exception("建立會員後仍查無會員")

    member = member_payload.get("member", {}) or {}
    member_id = str(member.get("member_id", ""))
    existing_member_warning = (
        f"⚠️ 這支電話（{phone}）其實已經是舊客會員（姓名：{existing_member_name or member.get('name', '')}"
        f"{'，Email：' + existing_member_email if existing_member_email else ''}），不是新客！"
        "建議改用「舊客快速建單」流程處理，避免漏看歷史訂單/地址。"
        if is_existing_member and not customer.get("same_batch_member") else ""
    )

    # 新會員建立完成後，直接使用舊客建單的唯一核心流程。
    # 不再於本函式另做一套 calculate_hour/get_section，避免相同日期時段
    # 在新客與舊客流程得到不同班表結果。
    _lookup_for_order = {
        "session": session,
        "token": csrf,
        "phone": phone,
        "member_payload": member_payload,
        "base_url": base_url,
        "env_name": env_name,
    }
    _shared_result = quick_create_order(
        env_name=env_name,
        payway=payway,
        region=get_region_by_address(address, ACCOUNTS) or "台北",
        lookup_result=_lookup_for_order,
        address=address,
        clean_type_id=clean_type_id,
        date_s=date_s,
        period_s=period_s,
        hour=hour,
        person=person,
        carrier_info=carrier_info,
        company_no=company_no,
        company_title=company_title,
        invoice_type_override=invoice_type,
        carrier_type_id_override=carrier_type_id,
        donate_code_override=donate_code,
        discount_code=discount_code,
        extra_fields={
            "ping": ping,
            "serviceType": service_type,
            "room": str(customer.get("room", "0")),
            "bathroom": str(customer.get("bathroom", "0")),
            "balcony": str(customer.get("balcony", "0")),
            "livingroom": str(customer.get("livingroom", "0")),
            "kitchen": str(customer.get("kitchen", "0")),
            "window": str(customer.get("window", "")),
            "shutter": str(customer.get("shutter", "")),
            "clothes": str(customer.get("clothes", "0")),
            "dyson": str(customer.get("dyson", "0")),
            "refrigerator": str(customer.get("refrigerator", "0")),
            "disinfection": str(customer.get("disinfection", "0")),
            "go_abord": str(customer.get("go_abord", "0")),
            "home_move": str(customer.get("home_move", "0")),
            "storage": str(customer.get("storage", "0")),
            "cabinet": str(customer.get("cabinet", "0")),
            "quintuple": str(customer.get("quintuple", "0")),
            "office": str(customer.get("office", "0")),
            "meetingroom": str(customer.get("meetingroom", "0")),
            "toilet": str(customer.get("toilet", "0")),
            "tearoom": str(customer.get("tearoom", "0")),
            "seat": str(customer.get("seat", "0")),
            **({"uncleaned": "1"} if str(customer.get("uncleaned", "0")) == "1" else {}),
            **({"pet": "1"} if str(customer.get("pet", "0")) == "1" else {}),
            "memo": memo,
            "notice": notice,
            "period": actual_time,
        },
        allow_auto_lemon_shift=allow_auto_lemon_shift,
    )
    _shared_result.update({
        "member_id": member_id,
        "date_s": date_s,
        "period_s": period_s,
        "period": period_s,
        "actual_period": actual_time,
        "hour": hour,
        "person": person,
        "existing_member_warning": existing_member_warning,
        "day_type": _day_type_from_date(date_s),
    })
    return _shared_result






def resolve_backend_booking_address(
    session, member_payload, address, token, clean_type_id, phone="",
    refresh_saved_address_via_native_form=True,
):
    """依後台原生「查詢地區」按鈕取得服務區域，不自行查地圖或猜區域。"""
    best_addr = dict(pick_best_address_info(member_payload, address) or {})
    selected_address = str(address).strip()
    best_addr["address"] = selected_address
    address_parts = _split_booking_address(selected_address)
    if not refresh_saved_address_via_native_form:
        # 批次維持原本的下拉地址流程：保留匹配到的 addressId 與該地址保存欄位；
        # 不額外啟動單筆舊客使用的瀏覽器表單刷新。
        best_addr["country_id"] = address_parts.get("country_id") or best_addr.get("country_id", "")
        return best_addr, address_parts, {}
    member = member_payload.get("member", {}) if isinstance(member_payload, dict) else {}
    if best_addr.get("addressId"):
        member_addresses = member.get("memberAddressList", []) if isinstance(member, dict) else []
        matching = next(
            (
                item for item in member_addresses
                if str(item.get("id") or "").strip() == str(best_addr["addressId"]).strip()
            ),
            {},
        )
        purchase = matching.get("purchase") if isinstance(matching.get("purchase"), dict) else {}
        best_addr["notice"] = str(
            matching.get("memo")
            or purchase.get("notice")
            or purchase.get("service_notice")
            or best_addr.get("notice")
            or ""
        )
        # 舊客已有相同下拉地址時，只選該 addressId，沿用該地址保存的區域資料
        # 與客服備註。下拉選取不保證會觸發 /ajax/check_contain，不能再等待
        # 地址定位回覆；否則正確的既有地址會被誤判為查詢逾時。
        best_addr["country_id"] = best_addr.get("country_id") or address_parts.get("country_id", "")
        return best_addr, address_parts, {}

    # 舊客下拉選單沒有相同地址時，才視為新增地址並操作後台原生查詢地區。
    _assert_address_region_resolved(address_parts, selected_address)
    member_id = str(member.get("member_id") or "")
    if not member_id:
        raise Exception("查詢地區前缺少會員編號，已停止成單")

    # 只操作後台自己的查詢地區按鈕；該頁如何定位地址由後台負責。
    from backend_address_form import query_native_address
    addr_check = query_native_address(
        session, orders.BASE_URL, member_id, selected_address, clean_type_id,
        city=address_parts.get("city", ""),
        country_id=address_parts.get("country_id", ""),
        address_id=best_addr.get("addressId", ""),
        phone=phone or member.get("phone") or member.get("mobile") or member.get("tel") or "",
        # 比照手動操作：選好縣市／鄉鎮市區後，地址欄仍填完整地址（只填路名會讓後台地圖定位失敗，
        # 回覆「此地址尚未開放服務」）。
        address_detail=selected_address,
        district=address_parts.get("district", ""),
    )
    area_info = addr_check.get("area") if isinstance(addr_check, dict) else {}
    if not isinstance(area_info, dict):
        area_info = {}
    area_id = area_info.get("area_id") or area_info.get("areaId")
    company_id = area_info.get("company_id") or area_info.get("companyId")
    if not area_id or not company_id:
        raise Exception("後台查詢地區未回傳服務區域，已停止成單")

    # country_id 是後台縣市區下拉值，與服務區域 area_id 不同；不互相猜值。
    best_addr["country_id"] = address_parts.get("country_id") or best_addr.get("country_id", "")
    best_addr["area_id"] = area_id
    best_addr["company_id"] = company_id
    best_addr["lat"] = area_info.get("lat") or best_addr.get("lat", "")
    best_addr["lng"] = area_info.get("lng") or best_addr.get("lng", "")
    _validate_area_not_known_bad(selected_address, area_info, context="查詢地區")
    _validate_address_before_submit(selected_address, area_id, context="查詢地區")
    return best_addr, address_parts, addr_check


def _query_booking_slot_with_lemon_retry(session, base_url, payway, data, token, slot, allow_auto_lemon_shift):
    """與批次一致：查完整班表，必要時補班、更新 token 並重新查詢。"""
    raw = orders.get_all_sections_raw(session, data, token)
    found = slot_exists_in_section_response(raw, slot)
    cleaners = extract_cleaners_from_section_response(raw, slot) if found else []
    need = int(data["person"])
    pre = {}
    # checkbox 存在但沒有姓名，不代表無人；批次以後台 checkbox 為準。
    shortage = not found or (bool(cleaners) and len(cleaners) < need)
    if shortage and allow_auto_lemon_shift:
        service_date, period = slot.split("_", 1)
        # v8.68：先用查詢班表（依客人地址）看缺幾人，只補缺額；仍查不到時段才一次多補 1 位，
        # 最多補到需要人數。本次補勾的檸檬人記錄下來，成單後沒用到的取消勾班。
        available = len(cleaners) if cleaners else count_section_available(session, data, token, slot)
        add_count, basis = lemon_shortfall(need, available, len(cleaners))
        tracker = _LEMON_TRACKER.get()
        total_added = 0
        msgs = []
        while True:
            step = ensure_lemon_cleaner_shifts(
                session=session, base_url=base_url, service_date=service_date,
                period_s=period, person_count=str(add_count),
            ) or {}
            ids = list(step.get("assigned_ids") or [])
            names = list(step.get("assigned") or [])
            if tracker is not None and ids:
                tracker.append({"session": session, "base_url": base_url, "date": service_date,
                                "period": period, "added": list(zip(ids, names))})
            total_added += len(names)
            pre.setdefault("assigned", []).extend(names)
            pre.setdefault("skipped", []).extend(step.get("skipped") or [])
            pre["success"] = bool(step.get("success"))
            msgs.append(str(step.get("message") or ""))
            token = _get_booking_token_for_payway(session, base_url, payway)
            raw = orders.get_all_sections_raw(session, data, token)
            found = slot_exists_in_section_response(raw, slot)
            if found or not step.get("success") or total_added >= need:
                break
            add_count = 1
            msgs.append("仍查無此時段，再補 1 位")
        pre["message"] = f"{basis}；" + "；".join(m for m in msgs if m)
    if not found:
        service_date_of_slot = slot.split("_", 1)[0]
        out_of_area = bool(pre.get("success") and pre.get("assigned"))
        # v8.67：只顯示補班統計，不逐位列出檸檬人（逐位原因留在 pre["skipped"]）。
        shift_message = str(pre.get("message") or "")
        period_of_slot = slot.split("_", 1)[1] if "_" in slot else ""
        others = _sections_on_date(raw, service_date_of_slot)
        raise (OutOfServiceAreaError if out_of_area else Exception)(
            f"{service_date_of_slot} {period_of_slot}（{data.get('person', '')} 人）無可預約人力："
            "後台查詢班表結果沒有這個時段。"
            + (f"補檸檬人結果：{shift_message}。" if shift_message else "")
            + (f"當天可預約：{others}。" if others else "當天沒有任何可預約時段。")
            + ("補勾的檸檬人後台仍未算入此地址可派人數，可能此地址不在檸檬人服務區域；未送出訂單。" if out_of_area else "")
        )
    return raw, token, pre


def _prepare_booking_data(
    env_name, payway, lookup_result, address, clean_type_id,
    date_s, period_s, hour, person="2", fallback_fare="0", discount_code="",
    payment_type="", carrier_info="", company_no="", company_title="",
    invoice_type_override="", carrier_type_id_override="", donate_code_override="",
    extra_fields=None, pricing_balance=None, pricing_tier=None,
):
    """成單步驟 1–5：會員、地址（查詢地區）、坪數與計算時數；查班表前的共用資料。"""
    payway = normalize_booking_payway(payway)
    base_url = _configure_environment(env_name)
    session = lookup_result["session"]
    token = _get_booking_token_for_payway(session, base_url, payway)
    member_payload = lookup_result["member_payload"]
    phone = lookup_result["phone"]
    member_name = (member_payload.get("member", {}) or {}).get("name", "") if member_payload else ""
    if not member_payload:
        raise Exception("此電話查無會員資料，請先走新客人資訊收集流程建立會員後再建單")
    member = member_payload.get("member", {})
    # 每筆都重新查詢會員再比對地址下拉：同一次建立多筆時，第 1 筆新增的地址
    # 已存進後台下拉，後續各筆要選該 addressId。價格仍用原本查詢時的餘額。
    address_payload = (get_member(session, phone, token, clean_type_id) if phone else None) or member_payload
    best_addr, address_parts, addr_check = resolve_backend_booking_address(
        session, address_payload, address, token, clean_type_id, phone=phone,
    )
    address_for_lookup = str(best_addr.get("address") or address).strip()
    address_for_submit = address_for_lookup
    selected_address = address_for_lookup
    area_info = addr_check.get("area") if isinstance(addr_check.get("area"), dict) else {}
    purchase_info = addr_check.get("purchase") if isinstance(addr_check.get("purchase"), dict) else {}
    fare_from_check = first_nonzero(
        purchase_info.get("fare") if purchase_info else "",
        purchase_info.get("car_fare") if purchase_info else "",
        purchase_info.get("traffic_fee") if purchase_info else "",
        area_info.get("fare") if area_info else "",
        area_info.get("car_fare") if area_info else "",
        area_info.get("traffic_fee") if area_info else "",
        find_nested_value(addr_check, ["fare", "car_fare", "traffic_fee", "trafficFee", "車馬費"]),
        best_addr.get("fare", ""),
        default=str(fallback_fare or "0"),
    )
    best_addr["fare"] = fare_from_check
    invoice_type = str(first_nonzero(invoice_type_override, purchase_info.get("invoiceType") if purchase_info else "", find_nested_value(addr_check, ["invoiceType", "invoice_type"]), default="2"))
    carrier_type_id = str(first_nonzero(carrier_type_id_override, purchase_info.get("carrierTypeId") if purchase_info else "", default="1"))
    carrier_info = str(first_nonzero(carrier_info, purchase_info.get("carrierInfo") if purchase_info else "", member.get("email") or "", default=""))
    company_title = str(first_nonzero(company_title, purchase_info.get("companyTitle", "") if purchase_info else "", default=""))
    company_no = str(first_nonzero(company_no, purchase_info.get("companyNo", "") if purchase_info else "", default=""))
    donate_code = str(first_nonzero(
        donate_code_override,
        purchase_info.get("donateCode", "") if purchase_info else "",
        default="8585",
    ))
    # 舊客成單沒指定發票、後台也沒回傳該地址上次的發票時，沿用上一次訂單的發票設定
    # （既有地址不會回傳 purchase，否則會落到預設二聯會員載具）。儲值金訂單不帶發票欄位。
    if (not invoice_type_override and not company_no and not carrier_info
            and not purchase_info and payway != "儲值金"):
        _prev = _last_order_invoice_kwargs(session, phone, member.get("email") or "")
        if _prev:
            invoice_type = _prev["invoice_type_override"]
            carrier_type_id = _prev["carrier_type_id_override"] or carrier_type_id
            carrier_info = _prev.get("carrier_info", "")
            company_title = _prev.get("company_title", "")
            company_no = _prev.get("company_no", "")
            donate_code = _prev.get("donate_code_override", donate_code)
            payment_type = _prev.get("payment_type", payment_type)
    old_purchase = best_addr.get("purchase", {}) if isinstance(best_addr.get("purchase"), dict) else {}

    def pick(key, default=""):
        value = old_purchase.get(key)
        return value if value not in (None, "") else default

    base_data = {
        "clean_type_id": clean_type_id, "phone": phone,
        "name": str(member.get("name") or "").strip(), "email": str(member.get("email") or "").strip(),
        "tel": str(member.get("tel") or phone), "line": str(member.get("line") or ""),
        "fbName": str(member.get("fb_name") or ""), "fb": str(member.get("fb") or ""),
        "memoProcess": str(member.get("memo_process") or ""), "memoFinance": str(member.get("memo_finance") or ""),
        "addressId": str(best_addr.get("addressId") or ""),
        "country_id": str(address_parts.get("country_id") or best_addr.get("country_id") or pick("country_id", "")),
        "address": address_for_submit, "ping": str(pick("ping", "4")),
        "room": str(pick("room", "0")), "bathroom": str(pick("bathroom", "0")),
        "balcony": str(pick("balcony", "0")), "livingroom": str(pick("livingroom", "0")),
        "kitchen": str(pick("kitchen", "0")), "window": str(pick("window", "")),
        "shutter": str(pick("shutter", "")), "clothes": str(pick("clothes", "0")),
        "dyson": str(pick("dyson", "0")), "refrigerator": str(pick("refrigerator", "0")),
        "disinfection": str(pick("disinfection", "0")), "go_abord": str(pick("go_abord", "0")),
        "home_move": str(pick("home_move", "0")), "storage": str(pick("storage", "0")),
        "cabinet": str(pick("cabinet", "0")), "quintuple": str(pick("quintuple", "0")),
        # 辦公室清潔細項（辦公室／會議室／廁所／茶水間／座位），沿用上一筆同地址訂單。
        "office": str(pick("office", "0")), "meetingroom": str(pick("meetingroom", "0")),
        "toilet": str(pick("toilet", "0")), "tearoom": str(pick("tearoom", "0")),
        "seat": str(pick("seat", "0")),
        **({"uncleaned": "1"} if str(pick("uncleaned", "0")) == "1" else {}),
        **({"pet": "1"} if str(pick("pet", "0")) == "1" else {}),
        "hour": str(int(float(hour))), "price": "", "price_vvip": "",
        "person": str(person), "date_s": date_s, "period_s": period_s,
        "period": "", "cycle": "1", "fare": "", "memo": "",
        "notice": str(best_addr.get("notice") or old_purchase.get("notice") or ""),
        "discount_code": "" if callable(discount_code) else str(discount_code or ""),
        "payment": str(payment_type or ""),
        "carrierInfo": str(carrier_info or ""), "companyNo": str(company_no or ""),
        "companyTitle": str(company_title or ""), "payway": PAYWAY_MAP.get(payway, "2"),
        "invoice_type": invoice_type, "carrier_type_id": carrier_type_id,
        "carrier_info": carrier_info, "company_title": company_title,
        "company_no": company_no, "donate_code": donate_code, "is_backend": "477",
        "member_id": str(member.get("member_id") or ""),
        "company_id": str(best_addr.get("company_id") or best_addr.get("companyId") or pick("company_id", "")),
        "area_id": str(best_addr.get("area_id") or best_addr.get("areaId") or pick("area_id", "")),
        "lat": str(best_addr.get("lat") or pick("lat", "")),
        "lng": str(best_addr.get("lng") or pick("lng", "")),
    }
    if extra_fields:
        base_data.update(extra_fields)

    calc_result = calculate_hour(session, base_data, token)
    if not calc_result:
        raise Exception("計算時數失敗")
    calc_fields = extract_calc_fields(calc_result, fallback_hours=base_data["hour"], fallback_fare=best_addr.get("fare", "0"))
    base_data["price"] = str(calc_fields.get("price") or "0")
    base_data["price_vvip"] = str(calc_fields.get("price_vvip") or "0")
    pricing_config = load_config()
    if pricing_config["enabled"]:
        if pricing_tier:
            # 指定計價等級（例：儲值金補價差第二段年節期間一律一般客價）。
            tier = pricing_tier
        else:
            balance = pricing_balance if pricing_balance is not None else account_balance(member_payload)
            tier = customer_tier("existing", balance)
        apply_booking_price(base_data, tier, pricing_config)
    base_data["fare"] = first_nonzero(calc_fields.get("fare"), best_addr.get("fare"), default="0")
    if base_data["price"] in ("", "0", "0.0") and payway != "儲值金":
        raise Exception("計算時數後金額為 0，請確認坪數/時數設定是否正確")
    return {
        "payway": payway, "base_url": base_url, "session": session, "token": token,
        "base_data": base_data, "phone": phone, "member_name": member_name,
        "selected_address": selected_address,
    }


def _slot_of_block(joined_text, wanted_slots):
    """依訂單卡片的服務日期與時間，對回本次送出的 date_period。"""
    service_date, service_time = _parse_service_date_time_loose(joined_text)
    time_compact = str(service_time or "").replace(" ", "")
    for slot in wanted_slots:
        slot_date, slot_period = slot.split("_", 1)
        if service_date != slot_date:
            continue
        display = display_period_text(slot_period.split("-")[0], slot_period.split("-")[1]).replace(" ", "")
        if slot_period.replace(" ", "") in time_compact or (display and display in time_compact):
            return slot
    return ""


def _order_blocks_for_dates(session, phone, dates, max_pages=20):
    """依服務日期逐日查訂單列表並翻頁。

    後台訂單列表依服務日期由新到舊排序、每頁 20 筆；同一會員較晚日期的單很多時，
    較早日期的新單不會出現在第一頁，因此不能只讀第一頁。
    """
    blocks = {}
    for service_date in sorted(set(dates)):
        for page in range(1, max_pages + 1):
            params = dict(PURCHASE_FILTER_PARAMS_TEMPLATE)
            params.update({"phone": normalize_phone(phone), "clean_date_s": service_date,
                           "clean_date_e": service_date, "page": str(page)})
            resp = session.get(orders.PURCHASE_URL, params=params, headers=HEADERS, allow_redirects=True)
            if resp.status_code != 200:
                break
            page_blocks = [b for b in extract_order_cards_from_purchase_html(resp.text) if b.get("order_no")]
            new = [b for b in page_blocks if b["order_no"] not in blocks]
            if not new:
                break
            for block in new:
                blocks[block["order_no"]] = block
    return list(blocks.values())


def quick_create_stored_value_orders(
    env_name, region, lookup_result, address, clean_type_id, slots, hour, person="2",
    extra_fields=None,
):
    """儲值金頁一次勾選多個日期時段送出（與批次成單相同，date_list[] 多選）。

    slots 為 ``YYYY-MM-DD_HH:MM-HH:MM`` 清單，同一次送出的時段時數必須相同。
    回傳每個時段成立的訂單，以及後台沒有回傳（無人力）或送出後未成立的時段。
    """
    slots = [str(x) for x in slots or [] if str(x).strip()]
    if not slots:
        raise ValueError("尚未選擇要成立的日期時段")
    first_date, first_period = slots[0].split("_", 1)
    ctx = _prepare_booking_data(
        env_name, "儲值金", lookup_result, address, clean_type_id, first_date, first_period, hour,
        person=person, extra_fields=extra_fields,
    )
    session, base_url, token, base_data = ctx["session"], ctx["base_url"], ctx["token"], ctx["base_data"]
    phone, member_name = ctx["phone"], ctx["member_name"]
    # 步驟 5–6：查詢班表，只勾後台實際回傳的日期時段。
    raw = orders.get_all_sections_raw(session, base_data, token)
    available = [slot for slot in slots if slot_exists_in_section_response(raw, slot)]
    unavailable = [slot for slot in slots if slot not in available]
    if not available:
        return {"orders": [], "unavailable": unavailable, "not_created": [], "failed_count": 0}
    booking_url = _booking_url_for_payway(base_url, "儲值金")
    token = _fetch_csrf_from_url(session, booking_url) or token
    dates = [slot.split("_", 1)[0] for slot in available]
    before = {b["order_no"] for b in _order_blocks_for_dates(session, phone, dates)}
    resp = session.post(
        booking_url, data=booking_flow.build_submit_pairs(base_data, token, "儲值金", available),
        headers=HEADERS, allow_redirects=True,
    )
    created = {}
    # 第一次不等待直接查；數量不夠才逐步等後台出單。
    for wait_seconds in (0, 1, 2, 3, 5, 8):
        if wait_seconds:
            time.sleep(wait_seconds)
        for block in _order_blocks_for_dates(session, phone, dates):
            order_no = block.get("order_no")
            if not order_no or order_no in before or order_no in created:
                continue
            slot = _slot_of_block("\n".join(block.get("lines", [])), available)
            if slot:
                created[order_no] = slot
        if len(created) >= len(available):
            break
    orders_out = []
    for order_no, slot in created.items():
        date_s, period_s = slot.split("_", 1)
        orders_out.append({
            "order_no": order_no, "slot": slot, "date": date_s, "period_s": period_s,
            # 不再逐張開訂單明細；專員用查詢班表時後台回傳的名單。
            "staff": format_staff_from_cleaners(extract_cleaners_from_section_response(raw, slot), people=person),
            "session": session,
        })
    created_slots = list(created.values())
    not_created = []
    for slot in available:
        if slot in created_slots:
            created_slots.remove(slot)
        else:
            not_created.append(slot)
    return {
        "orders": orders_out, "unavailable": unavailable, "not_created": not_created,
        "failed_count": booking_flow.stored_value_failed_count(resp), "session": session,
    }
