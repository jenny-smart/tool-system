import base64
import email

import pytest

from tools.staff_payroll import mail_send


HEADER = ["mail", "name", "link", "202611", "memo"]


def _row(mail, name, area, file_id="F1"):
    return [mail, f" {name}", f"https://drive.google.com/file/d/{file_id}xxxxxxxxxxxx/view?usp=drivesdk",
            area, f"202611檸檬家事服務_{area}薪資單_{name}"]


class FakeWs:
    title = "202611"

    def __init__(self, rows):
        self.rows = [list(r) for r in rows]
        self.batches = []
        self.updates = []

    def get(self, rng, value_render_option=None):
        return self.rows

    def batch_update(self, data, value_input_option=None):
        self.batches.extend(data)

    def update(self, range_name=None, values=None, value_input_option=None):
        self.updates.append((range_name, values))


class FakeGmail:
    def __init__(self, sent_before=None):
        self.sent = []
        self.sent_before = sent_before or {}
        self._pending = None

    def users(self):
        return self

    def messages(self):
        return self

    def send(self, userId, body):
        self.sent.append(body)
        self._pending = {"id": "m", "threadId": f"t{len(self.sent)}"}
        return self

    def list(self, userId, q, maxResults):
        self._pending = {"messages": [{"id": k} for k in self.sent_before if k in q]}
        return self

    def get(self, userId, id, format, metadataHeaders):
        self._pending = self.sent_before[id]
        return self

    def execute(self):
        return self._pending


def _names(link):
    table = {"A": "202611台北薪資單_賴彥妃.pdf", "B": "202611桃園薪資單_黃信強.pdf"}
    return table[mail_send.drive_file_id(link)[0]]


ROWS = [_row("fei@example.com", "賴彥妃", "台北", "A"), _row("max@example.com", "黃信強", "桃園", "B")]


def _decode(body):
    from email import policy
    return email.message_from_bytes(base64.urlsafe_b64decode(body["raw"]), policy=policy.default)


def _send(rows, **kw):
    ws, gmail = FakeWs(rows), FakeGmail(kw.pop("sent_before", None))
    res = mail_send.send_payslip_mails(gmail, ws, "202611", "salary.lemon@gmail.com",
                                       link_file_name=_names, pause=0, **kw)
    return res, ws, gmail


def test_real_send_writes_status_and_sends_all():
    res, ws, gmail = _send(ROWS)
    assert res["sent"] == 2 and not res["failed"]
    assert [_decode(b)["To"] for b in gmail.sent] == ["fei@example.com", "max@example.com"]
    assert ws.updates[0] == ("F1:I1", [mail_send.STATUS_HEADERS])
    assert [b["range"] for b in ws.batches] == ["F2:I2", "F3:I3"]
    assert ws.batches[0]["values"][0][1] == mail_send.SENT


def test_test_mail_is_same_message_as_real_mail():
    _, _, real = _send(ROWS)
    res, ws, test = _send(ROWS, test_to="me@example.com")
    assert res["test"] and res["sent"] == 1 and res["test_name"] == "賴彥妃"
    assert ws.batches == [] and ws.updates == []  # 測試不寫回
    r, t = _decode(real.sent[0]), _decode(test.sent[0])
    assert t["To"] == "me@example.com"
    assert t["Subject"] == "【測試】" + r["Subject"]
    assert t["From"] == r["From"]
    assert t.get_body(("html",)).get_content() == r.get_body(("html",)).get_content()
    assert t.get_body(("plain",)).get_content() == r.get_body(("plain",)).get_content()


@pytest.mark.parametrize("test_to", ["", "me@example.com"])
def test_mismatch_blocks_whole_batch_in_both_modes(test_to):
    rows = ROWS + [_row("", "沈宛茹", "桃園", "B")]  # 無 Email，連結也是別人的
    with pytest.raises(RuntimeError, match="整批未寄出"):
        _send(rows, test_to=test_to)


def test_mismatch_records_failure_only_in_real_mode():
    rows = [ROWS[0], _row("x@example.com", "黃信強", "桃園", "A")]  # 連結檔案是賴彥妃
    ws, gmail = FakeWs(rows), FakeGmail()
    with pytest.raises(RuntimeError):
        mail_send.send_payslip_mails(gmail, ws, "202611", "m@x.com", link_file_name=_names, pause=0)
    assert gmail.sent == []
    assert ws.batches[0]["range"] == "F3:I3" and "連結檔案不是" in ws.batches[0]["values"][0][1]


def test_already_sent_rows_are_skipped_and_area_filter():
    rows = [ROWS[0] + ["2026/11/30 10:00:00", "已寄出", "", "t0"], ROWS[1]]
    res, _, gmail = _send(rows)
    assert res["sent"] == 1 and res["skipped"] == 1
    res, _, gmail = _send(ROWS, areas=["桃園"])
    assert [_decode(b)["To"] for b in gmail.sent] == ["max@example.com"]


def test_found_in_sent_folder_is_recorded_not_resent():
    sent_before = {"fei@example.com": {"internalDate": "1796000000000", "threadId": "old",
                                       "payload": {"headers": [{"name": "Subject",
                                                                "value": "202611檸檬家事服務_台北薪資單_賴彥妃"}]}}}
    res, ws, gmail = _send(ROWS, sent_before=sent_before)
    assert res["sent"] == 1 and res["skipped"] == 1
    assert ws.batches[0]["values"][0][3] == "old"


def test_check_row_rules():
    r = {"email": "a@b.co", "name": "賴彥妃", "area": "台北", "link": "x",
         "subject": "202610檸檬家事服務_台北薪資單_賴彥妃"}
    assert "本月" in mail_send.check_row(r, "202611")
    r["subject"] = "202611檸檬家事服務_桃園薪資單_賴彥妃"
    assert "台北" in mail_send.check_row(r, "202611")
    r["subject"] = "202611檸檬家事服務_台北薪資單_賴彥妃"
    assert mail_send.check_row(r, "202611") == ""


def test_month_tab_copy_clears_status_and_guards_resend():
    import gspread
    from tools.staff_payroll import mail_notify

    class Ws:
        def __init__(self, title, f_values=()):
            self.title, self.id, self.f = title, 1, list(f_values)
            self.cleared, self.acells = [], {}

        def batch_clear(self, ranges):
            self.cleared.extend(ranges)

        def update_acell(self, cell, value):
            self.acells[cell] = value

        def col_values(self, col):
            return self.f

    class Book:
        def __init__(self, sheets):
            self.sheets = sheets

        def worksheet(self, name):
            if name not in self.sheets:
                raise gspread.WorksheetNotFound(name)
            return self.sheets[name]

        def duplicate_sheet(self, sid, new_sheet_name):
            self.sheets[new_sheet_name] = Ws(new_sheet_name)
            return self.sheets[new_sheet_name]

    class Sheets:
        def clear_from_row(self, *a, **k):
            pass

    book = Book({"202611": Ws("202611", ["發送時間", "2026/11/30"])})
    new = mail_notify.ensure_month_tab(Sheets(), book, "202612")
    assert new.cleared == ["F1:I"] and new.acells == {"D1": "202612"}
    with pytest.raises(RuntimeError, match="寄出紀錄"):
        mail_notify.ensure_month_tab(Sheets(), book, "202611")


def test_fill_formulas_copies_a_and_e_to_every_row_and_clears_below():
    from tools.staff_payroll import mail_notify

    class Cell:
        def __init__(self, value):
            self.value = value

    class Ws:
        row_count = 1000

        def __init__(self):
            self.cleared = []

        def acell(self, cell, value_render_option=None):
            return Cell({"A2": "=vlookup(B2,mail!A:B,2,false)", "E2": ""}[cell])

        def batch_clear(self, ranges):
            self.cleared.extend(ranges)

    class Sheets:
        def __init__(self):
            self.copied = []

        def copy_formula_down(self, ws, start_row, col, last_row, formula_text):
            self.copied.append((col, last_row, formula_text))

    ws, sheets = Ws(), Sheets()
    mail_notify.fill_formulas(sheets, ws, last_row=15)
    assert sheets.copied == [(1, 15, "=vlookup(B2,mail!A:B,2,false)"),
                             (5, 15, mail_notify.DEFAULT_FORMULAS[5])]
    assert ws.cleared == ["A16:A1000", "D16:E1000"]
