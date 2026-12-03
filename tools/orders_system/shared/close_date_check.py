# -*- coding: utf-8 -*-
"""近日期訂單檢查：同一位客人在今天以後有服務日期很接近的訂單，且至少一筆是客人自己在官網下的（非代客預訂）。

更新記錄：
2026-12-02（新增）
- 依服務日期查詢今天～今天＋N 天（每 7 天查一次、自動翻頁），付款狀態只查「已付款」「待付款」。
- 同電話分一組（檸檬保留帳號的保留單不算），同組任兩筆服務日期相差 ≤ 門檻天數就列出，
  但兩筆都是代客預訂的不列（客服自己排的）；代客預訂＋客人自訂、客人自訂＋客人自訂都列。
- 標示：同日同時段 🔴 疑似重複下單／同日不同時段 🟠 需確認／相差 1～3 天 🟡 需確認／4 天以上 ⚪ 提醒。
- 固定每週服務的客人剛好相差 7 天是正常的，所以門檻預設 6 天。只讀後台，不修改後台。
- 加速：各段查詢同時 4 個並行（共用登入 session）；加 progress 回呼，頁面顯示即時進度。
- 同日的組合（🔴／🟠）讀兩筆明細的客人備註，任一筆標示合併訂單（含「合併」）就不列。

手動執行（預設今天起 30 天、台北＋台中）：
    python -m shared.close_date_check --days 30 --gap 6 --regions 台北
"""
from __future__ import annotations

import argparse
import re
from datetime import date, datetime, timedelta

from shared.line_compare_sheet import TZ, _fetch_list, customer_name, is_proxy, proxy_booker

TOOL_NAME = "近日期訂單檢查：非代客預訂且服務日期接近"
DEFAULT_REGIONS = ("台北", "台中")
STATUSES = (("1", "已付款"), ("0", "待付款"))  # 後台 purchase_status 參數 → 顯示文字
DEFAULT_DAYS = 30
MAX_DAYS = 90
DEFAULT_GAP = 6
CHUNK_DAYS = 7
FETCH_WORKERS = 4
PHASE_FETCH = "查詢訂單"
PHASE_MEMO = "讀取客人備註"
MERGE_KEYWORD = "合併"  # 合併訂單客人備註：「A＋B合併訂單，…」（主子單）、「A＋B合併2人3小時」（訂單轉換）

LEVELS = (  # 排序用：數字小的排前面
    (0, "🔴 疑似重複下單"),
    (1, "🟠 同日不同時段"),
    (2, "🟡 相差 1～3 天"),
    (3, "⚪ 相差 4 天以上"),
)


def _reserve_phone() -> str:
    try:
        from shared.proxy_reserve import RESERVE_PHONE

        return RESERVE_PHONE
    except Exception:
        return "0939592628"


def normalize_phone(phone: str) -> str:
    return re.sub(r"\D", "", str(phone or ""))


def _parse_date(text: str):
    m = re.search(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", str(text or ""))
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def normalize_address(address: str) -> str:
    """比對用：去空白、臺→台、全形數字／符號轉半形。"""
    text = str(address or "").translate(str.maketrans("０１２３４５６７８９－", "0123456789-"))
    return re.sub(r"\s+", "", text).replace("臺", "台")


def level_of(gap: int, period_a: str, period_b: str) -> tuple[int, str]:
    if gap == 0:
        return LEVELS[0] if period_a and period_a == period_b else LEVELS[1]
    return LEVELS[2] if gap <= 3 else LEVELS[3]


_PHONE_LINE_RE = re.compile(r"^0\d[\d\-－\s]{7,}$")
_SKIP_LINE_RE = re.compile(r"^(?:(?:LC|TT|KK)\d+|代客預[訂約]\s*[：:].*)$")


def booker_name(row_text: str, fallback: str = "") -> str:
    """訂購人＝卡片上電話那一行的上一行（卡片順序：〔代客預訂：○○〕／訂購人／電話／Email）。

    不用 memo.extract_name_from_text_block：它只認 2～4 個中文字，公司名稱（英鼎資產股份有限公司）、
    英文姓名會被跳過，誤抓到下面的服務類型「居家清潔」。
    """
    lines = [x.strip() for x in str(row_text or "").splitlines() if x.strip()]
    for i, line in enumerate(lines):
        if _PHONE_LINE_RE.match(line):
            if i > 0 and not _SKIP_LINE_RE.match(lines[i - 1]) and not _PHONE_LINE_RE.match(lines[i - 1]):
                return lines[i - 1]
            break
    return customer_name(row_text, fallback) if is_proxy(row_text) else str(fallback or "")


def source_text(row_text: str) -> str:
    return f"代客預訂：{proxy_booker(row_text)}" if is_proxy(row_text) else "客人自訂"


# ------------------------------------------------------------
# 後台查詢
# ------------------------------------------------------------
def date_chunks(start: date, end: date) -> list[tuple[date, date]]:
    chunks = []
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(chunk_start + timedelta(days=CHUNK_DAYS - 1), end)
        chunks.append((chunk_start, chunk_end))
        chunk_start = chunk_end + timedelta(days=1)
    return chunks


def fetch_upcoming_orders(session, start: date, end: date, log=None, progress=None) -> list[dict]:
    """服務日期 start～end（含）內、已付款／待付款的訂單（含代客預訂），依訂單編號去重。

    每段（7 天 × 付款狀態）是一個查詢，同時 FETCH_WORKERS 個並行（共用同一個登入 session，
    與 memo.enrich_items_from_detail 相同做法）；每段內的翻頁仍依序。
    progress(階段, 已完成, 總數, 目前累計訂單筆數)：階段＝「查詢訂單」；開始前以 0 呼叫，之後每查完一段呼叫一次（在呼叫端執行緒）。
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from memo_system import memo

    log = log or (lambda m: None)
    if start > end:
        raise ValueError("開始日期不可晚於結束日期")
    if (end - start).days + 1 > MAX_DAYS:
        raise ValueError(f"一次最多查 {MAX_DAYS} 天")

    tasks = [(s, e, code, name) for s, e in date_chunks(start, end) for code, name in STATUSES]
    total = len(tasks)

    def _one(task):
        s, e, code, _name = task
        params = memo.blank_list_params()
        params["clean_date_s"] = s.strftime("%Y-%m-%d")
        params["clean_date_e"] = e.strftime("%Y-%m-%d")
        params["purchase_status"] = code
        return _fetch_list(session, params)

    results: dict[int, list[dict]] = {}
    seen: set[str] = set()
    if progress:
        progress(PHASE_FETCH, 0, total, 0)
    with ThreadPoolExecutor(max_workers=min(FETCH_WORKERS, total)) as pool:
        futures = {pool.submit(_one, task): i for i, task in enumerate(tasks)}
        for done, future in enumerate(as_completed(futures), start=1):
            i = futures[future]
            s, e, _code, name = tasks[i]
            results[i] = future.result()  # 任一段失敗就整個失敗，避免漏單卻顯示「沒有日期接近的訂單」
            seen.update(x["order_no"] for x in results[i])
            log(f"[服務日期 {s:%m/%d}～{e:%m/%d}｜{name}] {len(results[i])} 筆")
            if progress:
                progress(PHASE_FETCH, done, total, len(seen))

    # 依固定順序合併（同一段先已付款再待付款），結果不受並行完成先後影響
    orders: dict[str, dict] = {}
    for i, task in enumerate(tasks):
        for item in results[i]:
            if item["order_no"] not in orders:
                item["purchase_status_text"] = task[3]
                orders[item["order_no"]] = item
    log(f"服務日期 {start:%m/%d}～{end:%m/%d} 已付款＋待付款共 {len(orders)} 筆")
    return list(orders.values())


# ------------------------------------------------------------
# 比對
# ------------------------------------------------------------
def _order_view(item: dict) -> dict:
    text = item.get("row_text", "")
    return {
        "order_no": item.get("order_no", ""),
        "date": _parse_date(item.get("service_date", "")),
        "period": str(item.get("period", "") or ""),
        "source": source_text(text),
        "proxy": is_proxy(text),
        "status": item.get("purchase_status_text") or item.get("purchase_status_name", ""),
        "name": booker_name(text, item.get("name", "")),
        "address": str(item.get("address", "") or ""),
        "line_url": str(item.get("line_url", "") or ""),
    }


def find_close_orders(items: list[dict], today: date, max_gap: int = DEFAULT_GAP, stats: dict | None = None) -> list[dict]:
    """同電話、同地址、服務日期 ≥ today、相差 ≤ max_gap 天、且至少一筆非代客預訂的訂單組合。

    兩筆地址都有且不同（同一位客人不同地點）不列；有一筆讀不到地址時保留。
    stats 有給時填入 {"diff_address": 不同地址排除組數}。
    """
    reserve = normalize_phone(_reserve_phone())
    groups: dict[str, list[dict]] = {}
    for item in items:
        phone = normalize_phone(item.get("phone", ""))
        view = _order_view(item)
        if not phone or phone == reserve or not view["date"] or view["date"] < today:
            continue
        groups.setdefault(phone, []).append(view)

    pairs = []
    diff_address = 0
    for phone, orders in groups.items():
        orders.sort(key=lambda o: (o["date"], o["period"], o["order_no"]))
        for i, a in enumerate(orders):
            for b in orders[i + 1:]:
                gap = (b["date"] - a["date"]).days
                if gap > max_gap:
                    break
                if a["proxy"] and b["proxy"]:
                    continue  # 兩筆都是客服代訂，不列
                if a["address"] and b["address"] and normalize_address(a["address"]) != normalize_address(b["address"]):
                    diff_address += 1
                    continue  # 同一位客人不同地址（例：公司兩個據點），不列
                rank, label = level_of(gap, a["period"], b["period"])
                kind = "代客預訂＋客人自訂" if (a["proxy"] or b["proxy"]) else "客人自訂＋客人自訂"
                pairs.append({
                    "_rank": rank,
                    "標示": label,
                    "相差天數": gap,
                    "類型": kind,
                    "訂購人": a["name"] or b["name"],
                    "電話號碼": phone,
                    "LINE連結": a["line_url"] or b["line_url"],
                    "訂單A": a["order_no"],
                    "A服務日期": f"{a['date']:%Y/%m/%d}",
                    "A時段": a["period"],
                    "A來源": a["source"],
                    "A付款狀態": a["status"],
                    "訂單B": b["order_no"],
                    "B服務日期": f"{b['date']:%Y/%m/%d}",
                    "B時段": b["period"],
                    "B來源": b["source"],
                    "B付款狀態": b["status"],
                    "地址": a["address"] or b["address"],
                    "客人備註": "",  # 只有同日組合會讀明細填入（exclude_merged）
                })
    if stats is not None:
        stats["diff_address"] = diff_address
    pairs.sort(key=lambda p: (p["_rank"], p["A服務日期"], p["電話號碼"], p["訂單A"], p["訂單B"]))
    for p in pairs:
        p.pop("_rank")
    return pairs


_ORDER_NO_IN_MEMO_RE = re.compile(r"(?:LC|TT|KK)\d+")


def is_merged_memo(memo_text: str) -> bool:
    return MERGE_KEYWORD in str(memo_text or "")


def exclude_merged(session, pairs: list[dict], items: list[dict], log=None, progress=None) -> tuple[list[dict], int]:
    """同日的組合（🔴／🟠）讀兩筆訂單明細的客人備註，任一筆標示合併訂單就不列；回傳（保留的組合, 排除組數）。

    只有同日組合需要讀明細，筆數少；其他天數的組合不讀明細、直接保留。
    """
    from memo_system import memo

    log = log or (lambda m: None)
    same_day = [p for p in pairs if p["相差天數"] == 0]
    if not same_day:
        return pairs, 0
    by_no = {x["order_no"]: x for x in items}
    nos = sorted({no for p in same_day for no in (p["訂單A"], p["訂單B"]) if no in by_no})
    total = len(nos)
    if progress:
        progress(PHASE_MEMO, 0, total, total)
    log(f"[同日組合] {len(same_day)} 組，讀取 {total} 筆訂單明細的客人備註")
    targets = [by_no[no] for no in nos]
    for x in targets:
        x.pop("customer_memo", None)  # 沒讀到就維持沒有這個欄位，才分得出「空白」與「未讀到」
    memo.enrich_items_from_detail(session, targets, log=log)
    if progress:
        progress(PHASE_MEMO, total, total, total)
    unread = {x["order_no"] for x in targets if "customer_memo" not in x or not x.get("_detail")}
    if unread:
        log(f"[同日組合] ⚠️ {len(unread)} 筆訂單明細讀不到客人備註：{'、'.join(sorted(unread))}")
    memos = {x["order_no"]: str(x.get("customer_memo", "") or "").strip() for x in targets}
    merged = set()
    for no, text in memos.items():
        if no not in unread and is_merged_memo(text):
            merged.add(no)
            # 人工寫的合併備註可能只寫在其中一張；備註裡提到的訂單編號也算合併（例：主單寫「LC1＋LC2＋LC3合併…」→ LC2／LC3 那組也不列）
            merged.update(_ORDER_NO_IN_MEMO_RE.findall(text))

    def memo_cell(no):
        if no in unread:
            return "（未讀到客人備註）"
        return memos.get(no, "") or "（空白）"

    kept = []
    for p in pairs:
        if p["相差天數"] == 0:
            if {p["訂單A"], p["訂單B"]} & merged:
                continue
            p["客人備註"] = f"A：{memo_cell(p['訂單A'])}／B：{memo_cell(p['訂單B'])}"
        kept.append(p)
    excluded = len(pairs) - len(kept)
    if excluded:
        log(f"[同日組合] 客人備註標示合併訂單，排除 {excluded} 組")
    return kept, excluded


def check(session, today: date, days: int = DEFAULT_DAYS, max_gap: int = DEFAULT_GAP, log=None,
          progress=None) -> dict:
    """查今天～今天＋days-1 的訂單並比對；回傳 {"orders", "pairs", "merged_excluded", "address_excluded"}。

    progress(階段, 已完成, 總數, 筆數)：見 fetch_upcoming_orders／exclude_merged。
    """
    if days < 1:
        raise ValueError("天數至少 1 天")
    if max_gap < 0:
        raise ValueError("門檻天數不可小於 0")
    end = today + timedelta(days=days - 1)
    items = fetch_upcoming_orders(session, today, end, log=log, progress=progress)
    stats: dict = {}
    pairs = find_close_orders(items, today, max_gap, stats)
    if stats["diff_address"] and log:
        log(f"同一位客人不同地址，排除 {stats['diff_address']} 組")
    pairs, excluded = exclude_merged(session, pairs, items, log=log, progress=progress)
    return {"orders": len(items), "start": today, "end": end, "pairs": pairs, "merged_excluded": excluded,
            "address_excluded": stats["diff_address"]}


def phone_search_url(base_url: str, phone: str) -> str:
    """後台訂單管理用電話搜尋的結果頁（與 line比對、客人備註查詢共用）。"""
    from shared.customer_memo_schedule import phone_search_url as _url

    return _url(base_url, phone)


# ------------------------------------------------------------
# 指令列
# ------------------------------------------------------------
def run(env: str = "prod", days: int = DEFAULT_DAYS, max_gap: int = DEFAULT_GAP,
        regions=DEFAULT_REGIONS) -> dict:
    from shared.customer_memo_schedule import _preload_modules

    _preload_modules()
    from accounts import ACCOUNTS
    from memo_system import memo

    today = datetime.now(TZ).date()
    memo.set_env(env)
    result: dict = {}
    for region in regions:
        try:
            account = ACCOUNTS.get(region) or {}
            email, password = str(account.get("email") or ""), str(account.get("password") or "")
            if not email or not password:
                raise RuntimeError(f"{region}未設定後台帳密")
            memo.set_runtime_credentials(email, password)
            res = check(memo.login(), today, days, max_gap)
            result[region] = res
            # 紀錄只印筆數與訂單編號，不印客戶姓名、電話
            print(f"{region} 訂單 {res['orders']} 筆，日期接近 {len(res['pairs'])} 組"
                  f"（合併訂單排除 {res['merged_excluded']} 組、不同地址排除 {res['address_excluded']} 組）", flush=True)
            for p in res["pairs"]:
                print(f"  {p['標示']} {p['訂單A']}({p['A服務日期']}) ↔ {p['訂單B']}({p['B服務日期']}) {p['類型']}",
                      flush=True)
        except Exception as exc:
            result[region] = {"error": f"{type(exc).__name__}: {exc}"}
            print(f"ERROR {region} {result[region]['error']}", flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=TOOL_NAME)
    parser.add_argument("--env", default="prod")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS, help="從今天起查幾天（含今天）")
    parser.add_argument("--gap", type=int, default=DEFAULT_GAP, help="相差幾天以內算接近")
    parser.add_argument("--regions", default=",".join(DEFAULT_REGIONS), help="逗號分隔")
    args = parser.parse_args()
    regions = tuple(r.strip() for r in args.regions.split(",") if r.strip()) or DEFAULT_REGIONS
    run(env=args.env, days=args.days, max_gap=args.gap, regions=regions)


if __name__ == "__main__":
    main()
