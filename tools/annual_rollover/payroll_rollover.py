"""
tools/annual_rollover/payroll_rollover.py

「生成新年度 › 內勤薪資」：複製前一年度的內勤薪資檔並整理成新年度（2026-11-29 Jenny）。

檔案（根目錄》YYYY薪資》地區）：
  台北／{Y}台北薪資單總表   ← 有公式的主檔
  桃園／{Y}桃園薪資         ← 有公式的主檔
  台北／{Y}桃園薪資單總表   ← 用 IMPORTRANGE 從 {Y}桃園薪資 帶值（改指到新年度桃園薪資）

主檔整理：
  YYYY薪資總表
    - 1～12 月每月的列都照前一年度 12 月的名單建（12 月那幾列當範本，公式依新列位置換算）
    - 月份欄 A、索引 B 重寫；SUMIFS 的月份錨點（$A$n）一律指到該月第一列
    - 原底薪：1 月帶前一年度 12 月的數字，2～12 月＝上個月同一人
    - 津貼加給／交通津貼／績效獎金／代墊款清空；12 月的津貼加給放特休結算公式
    - 特休相關欄：前一年度結轉（YYYY特休）、特休結餘、當年度特休、剩餘特休改用姓名對假單統計
    - 月份下面的年度區塊照留，人員改成 12 月名單（今年度在職過的人），數字年度＋1
  假單統計
    - 清空 A2:G（前一年度請假紀錄）
    - L 欄改成前一年度 12 月名單（值），排除 PAYROLL_LEAVE_EXCLUDE（台北：賴彥妃）
    - AA＝IMPORTRANGE 前一年度檔 AV（12 月結轉時數）；AB 只放自動公式
    - AD:AE 手填欄清空；AH1＝新年度
  員工個資：只保留 12 月名單上的人
  分頁名稱裡的年度＋1（YYYY薪資總表、YYYY勞健保勞退…，同檔公式會跟著改）

鏡像檔（桃園薪資單總表）：所有 IMPORTRANGE 指到新年度桃園薪資，字串裡的「{Y}薪資總表」換成新年度。

找不到的人、無法換算的公式都不中斷，記在 log 最後一起列出。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

PAYROLL_ROW_NAMES = {"內勤薪資"}
PAYROLL_SUMMARY_SHEET = "{y}薪資總表"
LEAVE_SHEET = "假單統計"
EMPLOYEE_SHEET = "員工個資"

# 新年度檔案：(地區, 前一年度所在子資料夾, 檔名樣板, 種類)；鏡像檔要在主檔之後
# 子資料夾空白＝直接放在 YYYY薪資 底下；地區「共用」＝不論選哪一區都會生成
PAYROLL_FILES = [
    ("台北", "台北", "{y}台北薪資單總表", "source"),
    ("桃園", "桃園", "{y}桃園薪資", "source"),
    ("桃園", "台北", "{y}桃園薪資單總表", "mirror"),
    ("台北", "台北", "{y}元大帳戶-台北", "copy"),     # 內勤元大帳戶每次執行會清 A3:E 重寫，照抄即可
    ("桃園", "台北", "{y}元大帳戶-桃園", "copy"),
    ("共用", "", "{y}內勤薪資名冊", "roster"),        # 只留 mail 等分頁＋最近一個月 YYYYMM 分頁
]
SHARED_AREA = "共用"
_MONTH_TAB = re.compile(r"^\d{6}$")
MIRROR_SOURCE = {"{y}桃園薪資單總表": "{y}桃園薪資"}

# 假單統計 L 欄排除的人（仍留在薪資總表／員工個資）
PAYROLL_LEAVE_EXCLUDE = {"台北": ["賴彥妃"]}

# 假單統計：前一年度檔 L:AV，AV（12 月結轉）在第 37 欄
CARRY_RANGE = "假單統計!L:AV"
CARRY_INDEX = 37
# 假單統計每列要往下補公式的欄位（以第 2 列為範本）
LEAVE_FORMULA_COLS = ["M:W", "AC:AC", "AF:AK", "AS:AZ"]
LEAVE_CLEAR_COLS = ["L", "M:AK", "AS:AZ"]   # 名單以下多出來的列清掉（AM:AQ 對照表不在這裡面）
LEAVE_MANUAL_COLS = "AD:AE"

MANUAL_HEADERS = ["津貼加給", "交通津貼", "績效獎金", "代墊款"]

_REF = re.compile(r"(?<![A-Za-z0-9_.$])(\$?)([A-Z]{1,3})(\$?)(\d+)(?![\d(A-Za-z_])")
_ANCHOR = re.compile(r"\$A\$\d+")
_ID = re.compile(r"[A-Za-z0-9_-]{30,}")


# ============================================================
# 純函式（好測試）
# ============================================================
def col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def col_letters(index: int) -> str:
    letters, index = "", index + 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def _segments(formula: str) -> List[Tuple[bool, str]]:
    """切成 (是否在雙引號字串內, 文字)；字串內的內容不換算。"""
    parts, buf, inside = [], "", False
    for ch in formula:
        if ch == '"':
            if inside:
                parts.append((True, buf + ch))
                buf, inside = "", False
            else:
                if buf:
                    parts.append((False, buf))
                buf, inside = ch, True
        else:
            buf += ch
    if buf:
        parts.append((inside, buf))
    return parts


_RANGE = re.compile(r"(?<![A-Za-z0-9_.$])(\$?[A-Z]{1,3}\$?\d+)(:\$?[A-Z]{1,3}\$?\d+)?(?![\d(A-Za-z_])")
_ONE = re.compile(r"(\$?)([A-Z]{1,3})(\$?)(\d+)")


def shift_refs(formula: str, row_map, absolute: bool = False) -> Tuple[str, List[int]]:
    """把公式中本工作表的列參照用 row_map(old_row) -> new_row 換算。
    - 指到其他工作表（前面有「!」）的參照不動
    - 列號前有 $ 的絕對列預設不動；absolute=True 時第 4 列以下的絕對列也換算
    row_map 回傳 None 表示無法換算，該列號原樣保留並回報在第二個傳回值。"""
    unresolved: List[int] = []

    def one(ref: str) -> str:
        dollar_c, col, dollar_r, row = _ONE.fullmatch(ref).groups()
        n = int(row)
        if dollar_r and not (absolute and n > 3):
            return ref
        new = row_map(n)
        if new is None:
            unresolved.append(n)
            return ref
        return f"{dollar_c}{col}{dollar_r}{new}"

    def repl(m: re.Match) -> str:
        if m.start() > 0 and m.string[m.start() - 1] == "!":
            return m.group(0)
        first, rest = m.group(1), m.group(2)
        return one(first) + (":" + one(rest[1:]) if rest else "")

    out = "".join(text if quoted else _RANGE.sub(repl, text) for quoted, text in _segments(formula))
    return out, unresolved


def set_anchor(formula: str, start_row: int) -> str:
    """SUMIFS 的月份錨點 $A$n 一律改成該月第一列。"""
    if "$A:$A" not in formula:
        return formula
    return "".join(text if quoted else _ANCHOR.sub(f"$A${start_row}", text)
                   for quoted, text in _segments(formula))


def to_number(value: Any) -> Optional[float]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value or "").replace(",", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


@dataclass
class Cell:
    formula: str = ""
    value: Any = None          # userEnteredValue（非公式）
    effective: Any = None      # effectiveValue

    @property
    def entered(self) -> Any:
        return self.formula or ("" if self.value is None else self.value)

    @property
    def text(self) -> str:
        v = self.effective if self.effective is not None else self.value
        return "" if v is None else str(v).strip()


@dataclass
class Grid:
    rows: Dict[int, List[Cell]]   # 1-based 列號 → 該列儲存格

    def cell(self, row: int, col: int) -> Cell:
        cells = self.rows.get(row, [])
        return cells[col] if col < len(cells) else Cell()

    @property
    def last_row(self) -> int:
        return max(self.rows) if self.rows else 0

    @property
    def width(self) -> int:
        return max((len(c) for c in self.rows.values()), default=0)


def grid_from_api(row_data: List[Dict[str, Any]], start_row: int = 1) -> Grid:
    rows: Dict[int, List[Cell]] = {}
    for i, r in enumerate(row_data):
        cells = []
        for v in r.get("values", []):
            ue, ev = v.get("userEnteredValue", {}), v.get("effectiveValue", {})
            cells.append(Cell(
                formula=ue.get("formulaValue", ""),
                value=next((ue[k] for k in ("numberValue", "stringValue", "boolValue") if k in ue), None),
                effective=next((ev[k] for k in ("numberValue", "stringValue", "boolValue") if k in ev), None),
            ))
        rows[start_row + i] = cells
    return Grid(rows)


@dataclass
class MonthRow:
    row: int
    month: int
    code: str
    name: str


@dataclass
class SummaryLayout:
    month_rows: List[MonthRow]
    month_end: int            # 最後一個月份列
    lower_start: int          # 月份以下（索引列）開始的列
    headers: List[str]


_MONTH_HEAD = re.compile(r'^=A\$3&"\.(\d{2})"$')
_BLOCK_KEY = re.compile(r"^=A\$(\d+)&D(\d+)$")


def read_layout(grid: Grid, prev_year: int) -> SummaryLayout:
    """月份區：第 4 列起，B 欄是「=A$n&D自己」且第 n 列 A 欄是「=A$3&".MM"」的列（月份＝MM）。"""
    headers = [c.text for c in grid.rows.get(1, [])]
    month_rows: List[MonthRow] = []
    row = 4
    while row <= grid.last_row:
        key = _BLOCK_KEY.match(grid.cell(row, 1).formula)
        head = _MONTH_HEAD.match(grid.cell(int(key.group(1)), 0).formula) if key else None
        if not head:
            break
        month_rows.append(MonthRow(row, int(head.group(1)), grid.cell(row, 2).text, grid.cell(row, 3).text))
        row += 1
    return SummaryLayout(month_rows, row - 1, row, headers)


def december_roster(layout: SummaryLayout) -> Tuple[List[MonthRow], List[int]]:
    """12 月名單；沒有員工編號或姓名讀不到（#N/A）的列略過並回報列號。"""
    roster, skipped = [], []
    for r in layout.month_rows:
        if r.month != 12:
            continue
        if not r.code or not r.name or r.name.startswith("#"):
            skipped.append(r.row)
        else:
            roster.append(r)
    return roster, skipped


def header_col(headers: List[str], name: str) -> Optional[int]:
    return next((i for i, h in enumerate(headers) if h == name), None)


@dataclass
class SummaryColumns:
    base: Optional[int]
    manual: List[int]
    allowance: Optional[int]
    leave: Optional[int]          # 特休（當月請的時數）
    balance: Optional[int]        # 特休結餘
    carry: Optional[int]          # 前一年度結轉（例：2026 檔的「2024特休」或「2025特休」）
    grant: Optional[int]          # 當年度給的特休（例：2026 檔的「2026特休」）
    remain: Optional[int]         # 剩餘特休（公式＝假單統計 AC）


def summary_columns(headers: List[str], template: List[Cell], prev_year: int) -> SummaryColumns:
    grant = header_col(headers, f"{prev_year}特休")
    carry = next((i for i, h in enumerate(headers)
                  if re.fullmatch(r"\d{4}特休", h) and i != grant), None)
    remain = next((i for i, c in enumerate(template)
                   if re.fullmatch(r"='假單統計'!AC\$?\d+", c.formula)), None)
    return SummaryColumns(
        base=header_col(headers, "原底薪"),
        manual=[i for i in (header_col(headers, h) for h in MANUAL_HEADERS) if i is not None],
        allowance=header_col(headers, "津貼加給"),
        leave=header_col(headers, "特休"),
        balance=header_col(headers, "特休結餘"),
        carry=carry, grant=grant, remain=remain,
    )


def _lookup(col: str, row: int) -> str:
    return f"IFERROR(INDEX('{LEAVE_SHEET}'!${col}:${col},MATCH($D{row},'{LEAVE_SHEET}'!$L:$L,0)),0)"


def settlement_formula(base_col: str, row: int) -> str:
    return f"=ROUND(${base_col}{row}/240*N({_lookup('AW', row)}),0)"


@dataclass
class Plan:
    values: Dict[int, List[Any]] = field(default_factory=dict)   # 新列號 → 整列輸入值
    warnings: List[str] = field(default_factory=list)
    month_end: int = 0
    lower_end: int = 0
    format_source: Dict[int, int] = field(default_factory=dict)  # 新列號 → 舊列號（格式來源）
    roster: List[MonthRow] = field(default_factory=list)
    headers: Dict[int, str] = field(default_factory=dict)        # 第 1 列要改的標題（欄號 → 文字）


def plan_summary(grid: Grid, prev_year: int) -> Plan:
    """依前一年度薪資總表算出新年度整張表（第 4 列以下）的輸入值。"""
    plan = Plan()
    layout = read_layout(grid, prev_year)
    roster, skipped = december_roster(layout)
    plan.roster = roster
    for row in skipped:
        plan.warnings.append(f"薪資總表第 {row} 列（12 月）沒有員工編號或姓名，略過")
    if not roster:
        plan.warnings.append("薪資總表找不到 12 月名單，未整理")
        return plan
    width = grid.width
    k = len(roster)
    codes = [r.code for r in roster]
    template = [next((c for c in (grid.cell(r.row, i) for r in roster) if c.formula), Cell())
                for i in range(width)]
    cols = summary_columns(layout.headers, template, prev_year)
    overridden = {0, 1, *cols.manual, *(c for c in (cols.base, cols.allowance, cols.carry,
                                                      cols.balance, cols.grant, cols.remain) if c is not None)}
    # 標題：前一年度結轉欄＝「{前一年度}特休」、當年度欄＝「{新年度}特休」
    if cols.carry is not None:
        plan.headers[cols.carry] = f"{prev_year}特休"
    if cols.grant is not None:
        plan.headers[cols.grant] = f"{prev_year + 1}特休"

    by_month_code = {(r.month, r.code): r.row for r in layout.month_rows}
    old_pos = {r.row: (r.month, r.code) for r in layout.month_rows}

    def new_month_row(month: int, code: str) -> Optional[int]:
        if code not in codes or not 1 <= month <= 12:
            return None
        return 4 + (month - 1) * k + codes.index(code)

    # ---------- 月份區 ----------
    for m in range(1, 13):
        start = 4 + (m - 1) * k
        for j, person in enumerate(roster):
            r = start + j
            src = person.row
            src_cells = grid.rows.get(src, [])

            def mapper(old: int, _src=src, _m=m) -> Optional[int]:
                if old == _src:
                    return r
                if old in old_pos:   # 其他月份的列：保留相對月份差、同一人
                    om, oc = old_pos[old]
                    return new_month_row(_m + om - 12, oc)
                return old if old <= 3 else None

            jan_row = by_month_code.get((1, person.code))
            out: List[Any] = []
            for c in range(width):
                cell = src_cells[c] if c < len(src_cells) else Cell()
                value: Any = cell.entered
                if c in overridden:
                    value = ""
                elif cell.formula:
                    value, bad = shift_refs(cell.formula, mapper)
                    if bad and jan_row:   # 換算不了改用同一人 1 月那列的公式
                        jcell = grid.cell(jan_row, c)
                        if jcell.formula:
                            jmap = lambda old, _j=jan_row: r if old == _j else (old if old <= 3 else None)
                            value, bad = shift_refs(jcell.formula, jmap)
                    if bad:
                        plan.warnings.append(
                            f"{person.name} {m} 月 {col_letters(c)} 欄公式參照其他列（{bad}），已留空")
                        value = ""
                    value = set_anchor(value, start)
                out.append(value)
            out += [""] * (width - len(out))
            out[0] = f'=A$3&".{m:02d}"' if j == 0 else f"=A{r - 1}"
            out[1] = f"=A${start}&D{r}"
            for c in cols.manual:
                out[c] = ""
            if cols.base is not None:
                if m == 1:
                    base = to_number(grid.cell(src, cols.base).effective)
                    out[cols.base] = base if base is not None else grid.cell(src, cols.base).entered
                else:
                    out[cols.base] = f"={col_letters(cols.base)}{r - k}"
            if m == 12 and cols.allowance is not None and cols.base is not None:
                out[cols.allowance] = settlement_formula(col_letters(cols.base), r)
            if cols.carry is not None:
                out[cols.carry] = f"={_lookup('AA', r)}" if m == 1 else ""
            if cols.balance is not None and None not in (cols.leave, cols.grant):
                prev = (f"{col_letters(cols.carry)}{r}" if m == 1 and cols.carry is not None
                        else f"{col_letters(cols.balance)}{r - k}")
                out[cols.balance] = (f"={prev}-{col_letters(cols.leave)}{r}"
                                     f"+{col_letters(cols.grant)}{r}")
            if cols.grant is not None:
                out[cols.grant] = (f"=IFNA(VLOOKUP(B{r},'{LEAVE_SHEET}'!AH:AK,4,FALSE),0)"
                                   f"+IF(COUNTIF('{LEAVE_SHEET}'!$AX:$AX,B{r}),24,0)")
            if cols.remain is not None:
                out[cols.remain] = f"={_lookup('AC', r)}"
            plan.values[r] = out
            plan.format_source[r] = src
    plan.month_end = 3 + 12 * k

    # ---------- 月份以下：索引列、年度區塊 ----------
    # 年度區塊＝連續的列，B 欄是「=A$n&D自己」；A 欄有值的列是區塊第一列。
    # 每個區塊的人員改成 12 月名單（同一人沿用原本那列當範本，沒有就用區塊第一列）。
    items: List[Tuple[str, Any]] = []   # ("row", 舊列) 或 ("block", [舊列…])
    old = layout.lower_start
    while old <= grid.last_row:
        if _BLOCK_KEY.match(grid.cell(old, 1).formula):
            members = [old]
            nxt = old + 1
            while (nxt <= grid.last_row and _BLOCK_KEY.match(grid.cell(nxt, 1).formula)
                   and not grid.cell(nxt, 0).entered):
                members.append(nxt)
                nxt += 1
            items.append(("block", members))
            old = nxt
        else:
            items.append(("row", old))
            old += 1
    lower_map: Dict[int, int] = {}
    new_row = plan.month_end + 1
    for kind, item in items:
        if kind == "row":
            lower_map[item] = new_row
            new_row += 1
        else:
            lower_map[item[0]] = new_row     # 區塊第一列（其他區塊用 A$n 指到這裡）
            for m_ in item[1:]:              # 區塊內其他列：同一人對到新位置
                code = grid.cell(m_, 2).text
                if code in codes:
                    lower_map[m_] = new_row + codes.index(code)
            new_row += k

    def lower_mapper(old_row: int) -> Optional[int]:
        if old_row <= 3:
            return old_row
        if old_row in old_pos:
            om, oc = old_pos[old_row]
            return new_month_row(om, oc)
        return lower_map.get(old_row)

    def emit(src: int, r: int, mapper, who: str) -> List[Any]:
        src_cells = grid.rows.get(src, [])
        out: List[Any] = []
        for c in range(width):
            cell = src_cells[c] if c < len(src_cells) else Cell()
            value = cell.entered
            if cell.formula:
                value, bad = shift_refs(cell.formula, mapper, absolute=True)
                if bad:
                    plan.warnings.append(f"{who} {col_letters(c)} 欄參照的列已不存在（{bad}），已留空")
                    value = ""
            out.append(value)
        return out + [""] * (width - len(out))

    for kind, item in items:
        if kind == "row":
            r = lower_map[item]
            plan.values[r] = emit(item, r, lambda o, _s=item, _r=r: _r if o == _s else lower_mapper(o),
                                  f"薪資總表第 {item} 列")
            plan.format_source[r] = item
            continue
        members = item
        by_code = {grid.cell(m_, 2).text: m_ for m_ in members}
        first = lower_map[members[0]]
        head = grid.cell(members[0], 0)
        for j, person in enumerate(roster):
            r = first + j
            src = by_code.get(person.code, members[0])

            def mapper(o: int, _s=src, _r=r, _code=person.code) -> Optional[int]:
                if o == _s:
                    return _r
                if o in old_pos:    # 月份列：同月份、換成這個人
                    return new_month_row(old_pos[o][0], _code)
                return lower_mapper(o)

            out = emit(src, r, mapper, f"{person.name} 年度區塊")
            if j == 0:
                year = to_number(head.value) if not head.formula else None
                out[0] = int(year) + 1 if year else shift_refs(head.entered, lower_mapper, True)[0] \
                    if head.formula else head.entered
            else:
                out[0] = ""
            out[2] = person.code
            if cols.base is not None:   # 年度區塊的底薪一律＝這個人 12 月的原底薪
                out[cols.base] = f"={col_letters(cols.base)}{new_month_row(12, person.code)}"
            plan.values[r] = out
            plan.format_source[r] = src
    plan.lower_end = new_row - 1
    return plan


def leave_names(roster: List[MonthRow], area: str) -> List[str]:
    exclude = set(PAYROLL_LEAVE_EXCLUDE.get(area, []))
    names: List[str] = []
    for r in roster:
        if r.name not in exclude and r.name not in names:
            names.append(r.name)
    return names


def carry_formula(prev_file_id: str, row: int) -> str:
    return (f'=N(IFERROR(VLOOKUP($L{row},IMPORTRANGE("{prev_file_id}","{CARRY_RANGE}"),'
            f"{CARRY_INDEX},FALSE),0))")


ACCESS_CELL = "AR1"


def access_formula(prev_file_id: str) -> str:
    imp = f'IMPORTRANGE("{prev_file_id}","假單統計!AV1")'
    return f'=IF(ISERROR({imp}),{imp},"已連線"&(VALUE($AH$1)-1)&"檔")'


def grant_formula(row: int) -> str:
    """新年度 AB：週年月份加當年度特休時數，新人滿 6 個月那個月起加 24（手動加給不帶）。"""
    return (f'=IF(TEXT(AB$1,"yyyy/mm")>=AI{row},AK{row},0)'
            f'+IF(AND(YEAR(EDATE($AF{row},6))=VALUE($AH$1),'
            f'TEXT(AB$1,"yyyy/mm")>=TEXT(EDATE($AF{row},6),"yyyy/mm")),24,0)')


def latest_month_only(titles: List[str]) -> List[str]:
    """回傳要刪掉的月份分頁（YYYYMM），只留最新一個。"""
    months = sorted(t for t in titles if _MONTH_TAB.fullmatch(t))
    return months[:-1]


def bump_year_title(title: str) -> str:
    return re.sub(r"(?<!\d)(20\d{2})(?!\d)", lambda m: str(int(m.group(1)) + 1), title)


def retarget_importrange(formula: str, new_id: str, prev_year: int, new_year: int) -> str:
    """鏡像檔：IMPORTRANGE 第一個參數若是檔案 ID 字串就換成 new_id；字串裡的「{前一年度}薪資總表」換成新年度。"""
    def fix(text: str) -> str:
        if _ID.fullmatch(text.strip('"')):
            return f'"{new_id}"'
        return text.replace(f"{prev_year}薪資總表", f"{new_year}薪資總表")
    return "".join(fix(text) if quoted else text for quoted, text in _segments(formula))


# ============================================================
# Google Sheets 執行
# ============================================================
TMP_SHEET = "_換年度格式暫存"


class PayrollRollover:
    """rollover：new_year_generate.Rollover（提供 sheets／drive、log、dry_run、ensure_folder…）。"""

    def __init__(self, rollover):
        self.r = rollover
        self.sheets = rollover.sheets
        self.prev = rollover.prev_year
        self.new = rollover.new_year
        self.warnings: List[str] = []

    def log(self, msg: str) -> None:
        self.r.log(msg)

    # ---------- 檔案 ----------
    def run(self, areas: List[str], year_pairs) -> List[Dict[str, Any]]:
        records: List[Dict[str, Any]] = []
        if not year_pairs:
            self.log(f"  ⚠ 找不到 {self.prev}薪資 資料夾，內勤薪資檔未複製")
            return records
        old_year, new_year = year_pairs[0]
        old_subs = {f["name"]: f for f in self.r.children(old_year["id"]) if f["mimeType"].endswith("folder")}
        new_ids: Dict[str, Tuple[str, str]] = {}   # 新年度檔名樣板 → (舊 ID, 新 ID)
        for area, folder, pattern, kind in PAYROLL_FILES:
            if area not in areas and area != SHARED_AREA:
                continue
            old_name, new_name = pattern.format(y=self.prev), pattern.format(y=self.new)
            old_sub = old_subs.get(folder) if folder else old_year
            source = next((f for f in self.r.children(old_sub["id"]) if f["name"] == old_name), None) if old_sub else None
            if not source:
                self.log(f"  ⚠ 找不到 {folder or old_year['name']}/{old_name}")
                records.append({"kind": "檔案", "old_name": old_name, "old_id": "", "new_name": "找不到來源", "new_id": ""})
                continue
            if not folder:
                target = new_year
            elif str(new_year["id"]).startswith("(dry-run"):
                target = {"id": f"(dry-run:{folder})"}
            else:
                target = self.r.ensure_folder(new_year["id"], folder)
            copied, created = self.r.ensure_copy(source, target["id"], new_name)
            new_ids[pattern] = (source["id"], copied["id"])
            records.append({"kind": "檔案", "old_name": source["name"], "old_id": source["id"],
                            "new_name": copied["name"], "new_id": copied["id"], "created": created})
            if not created:
                self.log(f"  {new_name} 已存在，不重新整理（要重建請勾「重新生成」）")
                continue
            if self.r.dry_run:
                self.log(f"  （dry-run）會整理 {new_name}")
                continue
            try:
                if kind == "source":
                    self.process_source(copied["id"], source["id"], area)
                elif kind == "copy":
                    pass
                elif kind == "roster":
                    self.process_roster(copied["id"])
                else:
                    src_pattern = MIRROR_SOURCE[pattern]
                    old_src, new_src = new_ids.get(src_pattern, ("", ""))
                    if not new_src:
                        self.warnings.append(f"{new_name}：找不到 {src_pattern.format(y=self.new)}，IMPORTRANGE 未改")
                    else:
                        self.process_mirror(copied["id"], old_src, new_src)
            except Exception as exc:   # 一個檔失敗不中斷其他檔
                self.warnings.append(f"{new_name} 整理失敗：{exc}")
        if self.warnings:
            self.log("  ⚠ 內勤薪資需要確認：")
            for w in self.warnings:
                self.log(f"    - {w}")
        return records

    # ---------- 共用 ----------
    def _meta(self, file_id: str) -> Dict[str, Dict[str, Any]]:
        meta = self.sheets.spreadsheets().get(
            spreadsheetId=file_id, fields="sheets.properties(sheetId,title,gridProperties)").execute()
        return {s["properties"]["title"]: s["properties"] for s in meta.get("sheets", [])}

    def _grid(self, file_id: str, a1: str) -> Grid:
        res = self.sheets.spreadsheets().get(
            spreadsheetId=file_id, ranges=[a1], includeGridData=True,
            fields="sheets.data(startRow,rowData.values(userEnteredValue,effectiveValue))").execute()
        data = res["sheets"][0]["data"][0]
        return grid_from_api(data.get("rowData", []), data.get("startRow", 0) + 1)

    def _batch(self, file_id: str, requests: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not requests:
            return {}
        return self.sheets.spreadsheets().batchUpdate(spreadsheetId=file_id, body={"requests": requests}).execute()

    def _values(self, file_id: str, data: List[Dict[str, Any]]) -> None:
        if data:
            self.sheets.spreadsheets().values().batchUpdate(
                spreadsheetId=file_id, body={"valueInputOption": "USER_ENTERED", "data": data}).execute()

    def _clear(self, file_id: str, ranges: List[str]) -> None:
        if ranges:
            self.sheets.spreadsheets().values().batchClear(spreadsheetId=file_id, body={"ranges": ranges}).execute()

    def _rename_years(self, file_id: str, meta: Dict[str, Dict[str, Any]]) -> None:
        reqs = []
        for title, props in meta.items():
            new_title = bump_year_title(title)
            if new_title != title and new_title not in meta:
                reqs.append({"updateSheetProperties": {
                    "properties": {"sheetId": props["sheetId"], "title": new_title}, "fields": "title"}})
                self.log(f"  分頁改名：{title} → {new_title}")
        self._batch(file_id, reqs)

    # ---------- 主檔 ----------
    def process_source(self, file_id: str, prev_file_id: str, area: str) -> None:
        meta = self._meta(file_id)
        title = PAYROLL_SUMMARY_SHEET.format(y=self.prev)
        if title not in meta:
            self.warnings.append(f"{area}：找不到「{title}」分頁，薪資總表未整理")
            roster: List[MonthRow] = []
        else:
            roster = self.process_summary(file_id, meta[title])
        if roster:
            self.process_leave(file_id, meta.get(LEAVE_SHEET), prev_file_id, area, roster)
            self.process_employees(file_id, meta.get(EMPLOYEE_SHEET), roster)
        self._rename_years(file_id, self._meta(file_id))

    def process_summary(self, file_id: str, props: Dict[str, Any]) -> List[MonthRow]:
        title, sheet_id = props["title"], props["sheetId"]
        grid_props = props.get("gridProperties", {})
        last_col = col_letters(grid_props.get("columnCount", 26) - 1)
        grid = self._grid(file_id, f"'{title}'!A1:{last_col}{grid_props.get('rowCount', 1000)}")
        plan = plan_summary(grid, self.prev)
        self.warnings += [f"{title}：{w}" for w in plan.warnings]
        if not plan.values:
            return []
        old_last = grid.last_row
        end = max(old_last, plan.lower_end)
        width = max(len(v) for v in plan.values.values())
        reqs: List[Dict[str, Any]] = []
        if grid_props.get("rowCount", 0) < end:
            reqs.append({"appendDimension": {"sheetId": sheet_id, "dimension": "ROWS",
                                             "length": end - grid_props.get("rowCount", 0)}})
        reqs.append({"duplicateSheet": {"sourceSheetId": sheet_id, "newSheetName": TMP_SHEET}})
        reply = self._batch(file_id, reqs)
        tmp_id = next(r["duplicateSheet"]["properties"]["sheetId"]
                      for r in reply.get("replies", []) if "duplicateSheet" in r)
        try:
            self._clear(file_id, [f"'{title}'!A4:{col_letters(width - 1)}{end}"])
            rows = [plan.values.get(r, [""] * width) for r in range(4, plan.lower_end + 1)]
            rows = [row + [""] * (width - len(row)) for row in rows]
            data = [{"range": f"'{title}'!A4", "values": rows}, {"range": f"'{title}'!A3", "values": [[self.new]]}]
            data += [{"range": f"'{title}'!{col_letters(c)}1", "values": [[h]]} for c, h in plan.headers.items()]
            self._values(file_id, data)
            fmt = []
            for new_row, src in plan.format_source.items():
                fmt.append({"copyPaste": {
                    "source": {"sheetId": tmp_id, "startRowIndex": src - 1, "endRowIndex": src,
                               "startColumnIndex": 0, "endColumnIndex": width},
                    "destination": {"sheetId": sheet_id, "startRowIndex": new_row - 1, "endRowIndex": new_row,
                                    "startColumnIndex": 0, "endColumnIndex": width},
                    "pasteType": "PASTE_FORMAT"}})
            if old_last > plan.lower_end:
                fmt.append({"repeatCell": {
                    "range": {"sheetId": sheet_id, "startRowIndex": plan.lower_end, "endRowIndex": old_last,
                              "startColumnIndex": 0, "endColumnIndex": width},
                    "cell": {"userEnteredFormat": {}}, "fields": "userEnteredFormat"}})
            self._batch(file_id, fmt)
        finally:
            self._batch(file_id, [{"deleteSheet": {"sheetId": tmp_id}}])
        names = "、".join(r.name for r in plan.roster)
        self.log(f"  {title}：1～12 月依 {self.prev}.12 名單建立（{names}），共 {plan.month_end - 3} 列")
        return plan.roster

    def process_leave(self, file_id: str, props: Optional[Dict[str, Any]], prev_file_id: str,
                      area: str, roster: List[MonthRow]) -> None:
        if not props:
            self.warnings.append(f"{area}：找不到「{LEAVE_SHEET}」分頁")
            return
        sheet_id = props["sheetId"]
        names = leave_names(roster, area)
        n = len(names)
        old = self._grid(file_id, f"'{LEAVE_SHEET}'!L1:L{props.get('gridProperties', {}).get('rowCount', 1000)}")
        old_last = max([r for r, cells in old.rows.items() if cells and (cells[0].formula or cells[0].value)] or [1])
        last = n + 1
        reqs = []
        if n > 1:
            for rng in LEAVE_FORMULA_COLS:
                a, b = rng.split(":")
                reqs.append({"copyPaste": {
                    "source": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 2,
                               "startColumnIndex": col_index(a), "endColumnIndex": col_index(b) + 1},
                    "destination": {"sheetId": sheet_id, "startRowIndex": 2, "endRowIndex": last,
                                    "startColumnIndex": col_index(a), "endColumnIndex": col_index(b) + 1},
                    "pasteType": "PASTE_FORMULA"}})
        self._batch(file_id, reqs)
        clear = [f"'{LEAVE_SHEET}'!A2:G", f"'{LEAVE_SHEET}'!{LEAVE_MANUAL_COLS.split(':')[0]}2:{LEAVE_MANUAL_COLS.split(':')[1]}"]
        if old_last > last:
            for rng in LEAVE_CLEAR_COLS:
                a, b = (rng.split(":") + [rng])[:2]
                clear.append(f"'{LEAVE_SHEET}'!{a}{last + 1}:{b}{old_last}")
        self._clear(file_id, clear)
        data = [
            {"range": f"'{LEAVE_SHEET}'!L2", "values": [[name] for name in names]},
            {"range": f"'{LEAVE_SHEET}'!AA2", "values": [[carry_formula(prev_file_id, r), grant_formula(r)]
                                                       for r in range(2, last + 1)]},
            {"range": f"'{LEAVE_SHEET}'!AA1", "values": [[f"{self.prev}特休"]]},
            {"range": f"'{LEAVE_SHEET}'!AH1", "values": [[self.new]]},
            # AA 的 IMPORTRANGE 包在 IFERROR 裡，沒允許存取時只會顯示 0、看不到按鈕；
            # 另放一格不包的，點這格就會出現「允許存取」
            {"range": f"'{LEAVE_SHEET}'!{ACCESS_CELL}", "values": [[access_formula(prev_file_id)]]},
        ]
        self._values(file_id, data)
        skipped = [r.name for r in roster if r.name not in names]
        self.log(f"  {LEAVE_SHEET}：清空 A2:G；L 欄 {n} 人" + (f"（不含 {'、'.join(skipped)}）" if skipped else "")
                 + f"；AA 抓 {self.prev} 檔 AV 結轉（請點 {LEAVE_SHEET}!{ACCESS_CELL} 按「允許存取」）")

    def process_employees(self, file_id: str, props: Optional[Dict[str, Any]], roster: List[MonthRow]) -> None:
        if not props:
            return
        codes = {r.code for r in roster}
        grid = self._grid(file_id, f"'{EMPLOYEE_SHEET}'!A1:A{props.get('gridProperties', {}).get('rowCount', 1000)}")
        if any(c.formula.upper().startswith("=IMPORTRANGE") for cells in grid.rows.values() for c in cells[:1]):
            return   # 鏡像資料，不動
        drop = sorted((r for r, cells in grid.rows.items()
                       if r > 1 and cells and cells[0].text and cells[0].text not in codes), reverse=True)
        reqs = [{"deleteDimension": {"range": {"sheetId": props["sheetId"], "dimension": "ROWS",
                                               "startIndex": r - 1, "endIndex": r}}} for r in drop]
        self._batch(file_id, reqs)
        if drop:
            self.log(f"  {EMPLOYEE_SHEET}：移除不在 {self.prev}.12 名單的 {len(drop)} 人")

    # ---------- 內勤薪資名冊 ----------
    def process_roster(self, file_id: str) -> None:
        """只留最近一個月的 YYYYMM 分頁（下個月執行通知信時會複製它），其他分頁照留。"""
        meta = self._meta(file_id)
        drop = latest_month_only(list(meta))
        self._batch(file_id, [{"deleteSheet": {"sheetId": meta[t]["sheetId"]}} for t in drop])
        if drop:
            kept = max(t for t in meta if _MONTH_TAB.fullmatch(t))
            self.log(f"  內勤薪資名冊：刪除 {len(drop)} 個舊月份分頁，留 {kept}")

    # ---------- 鏡像檔 ----------
    def process_mirror(self, file_id: str, old_source_id: str, new_source_id: str) -> None:
        meta = self._meta(file_id)
        data = []
        for title, props in meta.items():
            cols = col_letters(max(props.get("gridProperties", {}).get("columnCount", 26), 1) - 1)
            grid = self._grid(file_id, f"'{title}'!A1:{cols}3")
            for r, cells in grid.rows.items():
                for c, cell in enumerate(cells):
                    a1 = f"'{title}'!{col_letters(c)}{r}"
                    if "IMPORTRANGE" in cell.formula.upper():
                        new_f = retarget_importrange(cell.formula, new_source_id, self.prev, self.new)
                        if new_f != cell.formula:
                            data.append({"range": a1, "values": [[new_f]]})
                    elif isinstance(cell.value, str) and old_source_id and cell.value.strip() == old_source_id:
                        data.append({"range": a1, "values": [[new_source_id]]})
        self._values(file_id, data)
        self.log(f"  IMPORTRANGE 改指到新年度桃園薪資（{len(data)} 格）")
        self._rename_years(file_id, meta)
