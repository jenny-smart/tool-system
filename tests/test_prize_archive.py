import io
import json
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest
from tools.invoice_center import invoice_archive as archive
from tools.invoice_center.ei_export_all import detect_download_format, archive_as_zip, _check_prize_option
from tools.invoice_center.prize_customers import customer_from_html


def workbook(rows, sheet='發票中獎資料'):
    buffer = io.BytesIO()
    pd.DataFrame(rows, columns=archive.PRIZE_HEADERS).to_excel(buffer, sheet_name=sheet, index=False)
    return buffer.getvalue()


ROW = ['115/07/29', 'DM51791397', 3600, '四獎', 4000, '', '載具', '', '', '']


@pytest.mark.parametrize('wrapped', [False, True])
def test_excel_inside_zip_and_excel_renamed_zip(tmp_path, wrapped):
    path = tmp_path / 'prize.zip'
    if wrapped:
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('清冊.xlsx', workbook([ROW]))
    else:
        path.write_bytes(workbook([ROW]))
    assert archive.prize_rows(path) == [ROW]


def test_empty_sheet_is_valid_but_missing_sheet_is_error(tmp_path):
    path = tmp_path / 'empty.xlsx'
    path.write_bytes(workbook([]))
    assert archive.prize_rows(path) == []
    path.write_bytes(workbook([], '錯誤工作表'))
    with pytest.raises(RuntimeError, match='工作表'):
        archive.prize_rows(path)


def test_xlsx_download_is_wrapped_in_real_archive(tmp_path):
    path = tmp_path / 'prize.xlsx'
    path.write_bytes(workbook([ROW]))
    assert detect_download_format(path) == 'xlsx'
    result = archive_as_zip(path, tmp_path / 'prize.zip')
    with zipfile.ZipFile(result) as z:
        assert z.namelist() == ['prize.xlsx']
    assert archive.prize_rows(result) == [ROW]


def html(items):
    return 'purchaseList: ' + json.dumps({'data': items})


def test_customer_exact_invoice_and_line():
    item = {'invoice_no': ROW[1], 'name': '測試客戶', 'address': '測試地址', 'member': {'line': 'https://line.me/test'}}
    assert customer_from_html(html([dict(item, invoice_no='DM00000000'), item]), ROW[1]) == ('測試客戶', '測試地址', 'https://line.me/test')
    # 2026-12-02：不一致或查不到的欄位留空，其他欄位照填（不再整批失敗）
    assert customer_from_html(html([item, dict(item, name='另一位')]), ROW[1]) == ('', '測試地址', 'https://line.me/test')
    assert customer_from_html(html([]), ROW[1]) == ('', '', '')


class FakeClient:
    """後台：中獎發票訂單有姓名、手機但沒有地址（儲值金購買）。"""
    def __init__(self, phone_orders=(), name_orders=()):
        from types import SimpleNamespace
        self.phone_orders, self.name_orders = list(phone_orders), list(name_orders)
        self.session = SimpleNamespace(base_url='https://backend')
        self.calls = []

    def get_purchase_page(self, params):
        from types import SimpleNamespace
        self.calls.append(params)
        if params.get('keyword') == ROW[1]:
            return SimpleNamespace(text=html([{'invoice_no': ROW[1], 'name': '王小明', 'address': '',
                                                'phone': '912345678', 'member': {}}]))
        return SimpleNamespace(text='')

    def search_orders_by_phone(self, phone):
        self.calls.append({'phone': phone})
        return self.phone_orders


def order(name, address):
    from types import SimpleNamespace
    return SimpleNamespace(customer_name=name, address=address)


def test_missing_address_is_found_by_phone(monkeypatch):
    from tools.invoice_center import prize_customers
    client = FakeClient(phone_orders=[order('王小明', '桃園市新址1號'), order('王小明', '桃園市舊址2號')])
    monkeypatch.setattr(prize_customers, 'BackendClient', lambda area: client)
    logs = []
    result = prize_customers.lookup_customers('桃園', [ROW[1]], log=logs.append)
    assert result[ROW[1]] == ('王小明', '桃園市新址1號', '')
    assert {'phone': '0912345678'} in client.calls
    assert any('用手機 0912345678 查到' in line for line in logs)


def test_missing_address_falls_back_to_name_then_keeps_name(monkeypatch):
    from tools.invoice_center import prize_customers
    client = FakeClient()
    monkeypatch.setattr(prize_customers, 'BackendClient', lambda area: client)
    monkeypatch.setattr(prize_customers, 'parse_purchase_list_page',
                        lambda text, base: [order('別人', '台北市'), order('王小明', '桃園市同名1號')])
    assert prize_customers.lookup_customers('桃園', [ROW[1]], log=lambda s: None)[ROW[1]][1] == '桃園市同名1號'
    assert any(call.get('name') == '王小明' for call in client.calls)

    monkeypatch.setattr(prize_customers, 'parse_purchase_list_page', lambda text, base: [])
    logs = []
    assert prize_customers.lookup_customers('桃園', [ROW[1]], log=logs.append)[ROW[1]] == ('王小明', '', '')
    assert any('缺少地址' in line for line in logs)


def test_blank_lookup_keeps_value_already_on_sheet(monkeypatch, tmp_path):
    path = tmp_path / 'p.xlsx'; path.write_bytes(workbook([ROW]))
    monkeypatch.setattr(archive, '_already_imported', lambda *a: True)
    monkeypatch.setattr(archive, '_ensure_sheet', lambda *a: 7)
    from tools.invoice_center import prize_customers
    monkeypatch.setattr(prize_customers, 'lookup_customers', lambda *a: {ROW[1]: ('王小明', '', '')})
    sheets = MagicMock()
    values = sheets.spreadsheets().values()
    values.get().execute.return_value = {'values': [['姓名', '地址', *archive.PRIZE_HEADERS], ['', '人工補的地址', *ROW]]}
    archive.import_prize(sheets, 'id', '20260910', path, area='桃園')
    data = values.batchUpdate.call_args.kwargs['body']['data']
    assert data[1] == {'range': "'中獎發票'!A2:B2", 'values': [['王小明', '人工補的地址']]}


def test_reimport_updates_same_row_and_links_name(monkeypatch, tmp_path):
    path = tmp_path / 'p.xlsx'; path.write_bytes(workbook([ROW]))
    monkeypatch.setattr(archive, '_already_imported', lambda *a: True)
    monkeypatch.setattr(archive, '_ensure_sheet', lambda *a: 7)
    from tools.invoice_center import prize_customers
    monkeypatch.setattr(prize_customers, 'lookup_customers', lambda *a: {ROW[1]: ('=客戶', '地址', 'https://line.me/test')})
    sheets = MagicMock()
    values = sheets.spreadsheets().values()
    values.get().execute.return_value = {'values': [['姓名', '地址', *archive.PRIZE_HEADERS], ['', '', *ROW]]}
    assert archive.import_prize(sheets, 'id', '20260708', path, area='台北') == 1
    body = values.batchUpdate.call_args.kwargs['body']
    assert body['valueInputOption'] == 'RAW'
    assert [d['range'] for d in body['data']] == ["'中獎發票'!C2:L2", "'中獎發票'!A2:B2"]
    link = sheets.spreadsheets().batchUpdate.call_args.kwargs['body']['requests'][0]['repeatCell']
    assert link['range']['startRowIndex'] == 1
    assert link['cell']['userEnteredFormat']['textFormat']['link']['uri'] == 'https://line.me/test'


def test_period_folder_creates_hyphen_name(monkeypatch):
    drive = MagicMock(); drive.files().list().execute.return_value = {'files': []}
    calls = []
    monkeypatch.setattr(archive, 'get_or_create_folder', lambda *a: calls.append(a) or 'folder')
    assert archive.get_or_create_period_folder(drive, 'parent', '09-10') == 'folder'
    assert calls[0][-1] == '09-10'


@pytest.mark.parametrize('with_labels', [False, True])
def test_radio_selects_all_and_excel_in_same_table_row(with_labels):
    from playwright.sync_api import sync_playwright
    def option(name, value, text, checked=False):
        field = f'<input type="radio" name="{name}" value="{value}" {"checked" if checked else ""}>{text}'
        return f'<label>{field}</label>' if with_labels else field
    source = '<table><tr><td>' + ''.join([
        option('status', 'all', '全部'), option('status', 'unprinted', '未列印', True),
        option('status', 'printed', '已列印'),
        '</td></tr><tr><td>', option('format', 'excel', 'Excel'), option('format', 'csv', 'CSV', True),
    ]) + '</td></tr></table>'
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(); page.set_content(source)
        _check_prize_option(page, '全部'); _check_prize_option(page, 'Excel')
        assert page.locator('input[name=status]:checked').input_value() == 'all'
        assert page.locator('input[name=format]:checked').input_value() == 'excel'
        browser.close()
