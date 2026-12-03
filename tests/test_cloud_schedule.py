"""Cloud Schedule Router：依主控表「排程設定」（這裡用預設值）派送；各功能各自去重。"""
import datetime as dt
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

from tools.scheduling import schedule_settings as ss

spec = importlib.util.spec_from_file_location('cloud_schedule', Path(__file__).parents[1] / 'scripts/cloud_schedule.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

# 測試用國定假日：2026-10-09（五）、2026-10-10（六，國慶）
HOLIDAYS = {dt.date(2026, 10, 9), dt.date(2026, 10, 10), dt.date(2027, 1, 1)}


def workday(day):
    return day.weekday() < 5 and day not in HOLIDAYS


class ScheduleTests(unittest.TestCase):
    def full(self, value, rules=None, invest=False):
        """invest=False 時排除 investment-system 的功能（每 10 分鐘都有，原本的完全比對才不受影響）；
        invest=True 時把預設不啟用的 investment-system 列當成已啟用來測時段。"""
        when = dt.datetime.fromisoformat(value).replace(tzinfo=m.TZ)
        rules = rules or ss.default_rules()
        if invest:
            for r in rules:
                if r.key.startswith('invest_'):
                    r.enabled = True
        jobs = m.plan(when, rules=rules, is_workday=workday)
        return jobs if invest else [j for j in jobs if not j[2].startswith('invest_')]

    def jobs(self, value, invest=False):
        return [(w, i) for w, i, _k in self.full(value, invest=invest)]

    def keys(self, value, invest=False):
        return [k for _w, _i, k in self.full(value, invest=invest)]

    def test_defaults_are_valid(self):
        rules = ss.default_rules()
        self.assertEqual([r.key for r in rules if r.errors], [])
        self.assertEqual({r.key for r in rules}, set(ss.FUNCTIONS))

    def test_original_daily_times(self):
        for hm, task in [('01:00','schedule_report'),('01:10','staff_schedule'),('01:20','orders_report'),('01:30','staff_info'),('07:00','notify')]:
            self.assertIn(('scheduled_daily.yml', {'target':task}),self.jobs('2026-09-30T'+hm))
        self.assertEqual(self.jobs('2026-09-30T05:00'), [('scheduled_field.yml',{'target':'field_all'})])
        self.assertEqual(self.jobs('2026-09-30T05:30'), [('scheduled_service.yml',{'target':'service_all'})])
        self.assertEqual(self.jobs('2026-09-30T06:00'), [])
        self.assertEqual(self.jobs('2026-09-30T06:01'), [])

    def test_month_end_and_leap_year(self):
        for date in ['2026-09-30','2026-02-28','2028-02-29','2026-12-31']:
            jobs=self.jobs(date+'T12:00')
            self.assertIn(('scheduled_monthly.yml',{'target':'half_month_orders_2','period':date[:7].replace('-','')+'-2'}),jobs)
            self.assertIn(('scheduled_daily.yml',{'target':'month_end_cleanup'}),self.jobs(date+'T22:00'))
        self.assertEqual(self.jobs('2028-02-28T12:00'),[('performance_report.yml',{})])
        self.assertIn(('scheduled_monthly.yml',{'target':'half_month_orders_1','period':'202611-1'}),self.jobs('2026-11-15T12:00'))
        self.assertEqual(self.jobs('2026-09-29T22:00'),[])

    def test_month_start_prior_period(self):
        for hm, target in [('00:00','prepaid_report'),('00:10','stored_value_settlement'),('00:20','stored_value_prepaid')]:
            self.assertIn(('scheduled_monthly.yml',{'target':target,'period':'202612-2'}),self.jobs('2027-01-01T'+hm))
        self.assertEqual(self.jobs('2027-01-01T00:40'),[])

    def test_month_start_finance_each_function_own_slot(self):
        for hm, key in [('01:00','vip_full_pipeline'),('09:00','revenue_reconcile'),('19:30','revenue_reconcile'),('04:00','deposit_report'),
                        ('04:30','review_monthly'),('07:00','month_start_queue_early'),('09:00','month_start_queue'),('06:00','fixed_expense'),
                        ('08:30','cash_gap_check')]:
            self.assertIn(key, self.keys('2026-11-01T'+hm))
            self.assertNotIn(key, self.keys('2026-11-02T'+hm))
        # 04:00 押金財報跟月初檢查同時段、同一個 workflow，兩個都派送
        self.assertTrue({'deposit_report', 'month_start_check'} <= set(self.keys('2026-11-01T04:00')))
        for hour in range(4, 24):
            self.assertIn('month_start_check', self.keys('2026-11-01T%02d:00' % hour))
        self.assertNotIn('month_start_check', self.keys('2026-11-01T03:00'))
        self.assertNotIn('month_start_check', self.keys('2026-11-02T09:00'))
        for day in range(2, 11):
            self.assertIn('cash_gap_followup', self.keys('2026-11-%02dT09:00' % day))
        self.assertNotIn('cash_gap_followup', self.keys('2026-11-11T09:00'))
        self.assertIn(('scheduled_finance.yml',{'target':'accounting_reminder'}),self.jobs('2026-11-10T10:00'))
        self.assertNotIn(('scheduled_finance.yml',{'target':'accounting_reminder'}),self.jobs('2026-12-10T10:00'))

    def test_fixed_expense_mail_and_transfer(self):
        # 5、8、10 日，遇例假日提前（2026-11-05 Jenny）：11/8 週日 → 11/6
        for day in (5, 6, 10):
            self.assertIn('fixed_expense_mail', self.keys('2026-11-%02dT09:00' % day))
        self.assertNotIn('fixed_expense_mail', self.keys('2026-11-08T09:00'))
        self.assertNotIn('fixed_expense_mail', self.keys('2026-11-09T09:00'))
        # 各區固定費用：每月 10 日 10:00（2026-12-02 Jenny：不在凌晨跑），遇例假日提前（2026/10/9、10/10 連假 → 10/8）
        self.assertNotIn('fixed_expense_remit', self.keys('2026-11-10T04:00'))
        self.assertIn('fixed_expense_remit', self.keys('2026-11-10T10:00'))
        self.assertIn('fixed_expense_remit', self.keys('2026-10-08T10:00'))
        self.assertNotIn('fixed_expense_remit', self.keys('2026-10-10T10:00'))
        self.assertNotIn('fixed_expense_remit', self.keys('2026-11-09T10:00'))

    def test_weekly_change_order_and_fubon(self):
        # 2026-11-03 週二、11-06 週五
        for day in ('2026-11-03', '2026-11-06'):
            self.assertIn(('scheduled_change_order_check.yml',{'target':'batch_scan'}), self.jobs(day+'T09:30'))
            self.assertIn(('scheduled_fubon_pending_check.yml',{}), self.jobs(day+'T10:30'))
        self.assertNotIn(('scheduled_fubon_pending_check.yml',{}), self.jobs('2026-11-03T10:00'))
        self.assertNotIn(('scheduled_change_order_check.yml',{'target':'batch_scan'}), self.jobs('2026-11-04T09:30'))
        self.assertIn(('scheduled_change_order_check.yml',{'target':'check'}), self.jobs('2026-11-04T10:00'))

    def test_mof_serial_earlier_on_holiday(self):
        # 雙月 18 日做下一期；單月不做
        self.assertNotIn('mof_serial', self.keys('2026-11-18T10:00'))
        self.assertIn('mof_serial', self.keys('2026-12-18T10:00'))
        self.assertNotIn('mof_serial', self.keys('2026-12-20T10:00'))
        # 2026-10-18 是週日 → 提前到 10-16（五）
        self.assertIn('mof_serial', self.keys('2026-10-16T10:00'))
        self.assertNotIn('mof_serial', self.keys('2026-10-18T10:00'))
        for day in range(19, 26):
            self.assertIn('mof_serial_check', self.keys('2026-12-%02dT09:20' % day))
            self.assertNotIn('mof_serial_check', self.keys('2026-11-%02dT09:20' % day))

    def test_yuanta_and_401(self):
        self.assertIn(('scheduled_yuanta_statement.yml',{}),self.jobs('2026-11-25T11:00'))
        # 2026-10-25 週日 → 提前到 10-23（五）
        self.assertIn(('scheduled_yuanta_statement.yml',{}),self.jobs('2026-10-23T11:00'))
        self.assertNotIn(('scheduled_yuanta_statement.yml',{}),self.jobs('2026-10-25T11:00'))
        self.assertIn(('Scheduled_gmail_401.yml',{}),self.jobs('2026-10-20T00:00'))
        self.assertNotIn(('Scheduled_gmail_401.yml',{}),self.jobs('2026-10-21T00:00'))

    def test_sheet_rows_override_and_validation(self):
        rows = [[True, "fixed_expense", "固定費用", "07:10", "每月", "1", "照跑", "直接執行", ""],
                [False, "review_monthly", "年度review", "04:30", "每月", "1", "照跑", "直接執行", ""],
                [True, "deposit_report", "押金", "04:05", "每月", "1", "照跑", "直接執行", ""],
                [True, "nope", "?", "04:00", "每日", "", "照跑", "直接執行", ""]]
        rules = [ss.parse_row(r) for r in rows]
        self.assertEqual(self.full('2026-11-01T07:10', rules), [('scheduled_finance.yml', {'target': 'fixed_expense'}, 'fixed_expense')])
        self.assertEqual(self.full('2026-11-01T04:30', rules), [])  # 停用
        self.assertTrue(rules[2].errors and rules[3].errors)  # 不是 10 分鐘倍數、不認得的代號
        self.assertEqual(self.full('2026-11-01T04:00', rules), [])

    def test_parse_time_range(self):
        times, errors = ss.parse_times("04:00~06:00 每小時, 08:30")
        self.assertEqual((times, errors), (["04:00", "05:00", "06:00", "08:30"], []))

    def test_existing_run_is_not_dispatched_again_per_function(self):
        now=dt.datetime.now(m.TZ)
        when=now.replace(minute=(now.minute//10)*10,second=0,microsecond=0)
        slot=when.strftime('%Y%m%dT%H%M')
        jobs=[('scheduled_finance.yml',{'target':'deposit_report'},'deposit_report'),
              ('scheduled_finance.yml',{'target':'month_start_check'},'month_start_check')]
        calls=[]
        def api(path, payload=None, repo='', token=''):
            calls.append((path, payload))
            return {'workflow_runs':[{'display_title':'cloud-'+slot+'-deposit_report'}]} if payload is None else {}
        with patch.object(m,'plan',return_value=jobs), patch.object(m,'api',side_effect=api), patch('sys.argv',['cloud_schedule','--timestamp',str(int(when.timestamp()))]):
            m.main()
        dispatched=[p for _path, p in calls if p is not None]
        self.assertEqual(dispatched, [{'ref':'main','inputs':{'target':'month_start_check','scheduled_slot':slot+'-month_start_check'}}])

    def _run_main(self, jobs, api, env=None):
        now=dt.datetime.now(m.TZ)
        when=now.replace(minute=(now.minute//10)*10,second=0,microsecond=0)
        with patch.object(m,'plan',return_value=jobs), patch.object(m,'api',side_effect=api), \
                patch.dict('os.environ', env or {}, clear=False), \
                patch('sys.argv',['cloud_schedule','--timestamp',str(int(when.timestamp()))]):
            m.main()
        return when.strftime('%Y%m%dT%H%M')

    def test_weekend_reminder_daily_1100_to_order_system(self):
        for day in ['2026-11-05', '2026-11-06', '2026-11-08']:
            self.assertIn(('jenny-smart/order-system:weekend-reminder-schedule.yml', {}), self.jobs(day+'T11:00'))
        self.assertNotIn('weekend_reminder', self.keys('2026-11-05T10:50'))
        self.assertEqual(ss.split_workflow('jenny-smart/order-system:weekend-reminder-schedule.yml'),
                         ('jenny-smart/order-system', 'weekend-reminder-schedule.yml'))
        self.assertEqual(ss.split_workflow('scheduled_daily.yml'), ('', 'scheduled_daily.yml'))

    def test_investment_system_rows(self):
        repo = 'jenny-smart/investment-system:'
        keys = lambda v: [k for k in self.keys(v, invest=True) if k.startswith('invest_')]
        # 2026-11-16 週一（月中，沒有月底固定）
        self.assertEqual(sorted(keys('2026-11-16T08:20')),
                         ['invest_fund_nav', 'invest_keepalive', 'invest_stock_dividends'])
        self.assertEqual(sorted(keys('2026-11-16T08:30')),
                         ['invest_fund_nav', 'invest_keepalive', 'invest_stock_dividends', 'invest_tw_prices'])
        self.assertIn('invest_keepalive', keys('2026-11-16T08:40'))   # 每 10 分鐘
        self.assertIn('invest_tw_prices', keys('2026-11-02T14:30'))
        self.assertNotIn('invest_tw_prices', keys('2026-11-02T14:40'))
        self.assertNotIn('invest_tw_prices', keys('2026-11-07T10:00'))       # 週六
        self.assertIn('invest_stock_radar', keys('2026-11-02T14:30'))
        self.assertIn('invest_night_futures', keys('2026-11-08T07:00'))      # 每天 07:00（含週日）
        self.assertNotIn('invest_night_futures', keys('2026-11-08T07:10'))
        # 美股：週一至五晚上、週二至六凌晨
        self.assertIn('invest_us_prices_night', keys('2026-11-06T23:50'))     # 週五
        self.assertNotIn('invest_us_prices_night', keys('2026-11-07T21:00'))  # 週六
        self.assertIn('invest_us_prices_morning', keys('2026-11-07T06:00'))   # 週六清晨
        self.assertNotIn('invest_us_prices_morning', keys('2026-11-07T06:10'))
        self.assertNotIn('invest_us_prices_morning', keys('2026-11-02T03:00'))  # 週一凌晨
        # 月底固定：1–10、28–31 日每 10 分鐘
        self.assertIn('invest_month_end_ledger', keys('2026-10-31T23:50'))
        self.assertIn('invest_month_end_ledger', keys('2026-11-10T00:10'))
        self.assertNotIn('invest_month_end_ledger', keys('2026-11-11T00:10'))
        self.assertIn('invest_snapshot', keys('2026-11-08T20:00'))
        self.assertIn((repo + 'tw-stock-prices.yml', {'mode': 'auto'}), self.jobs('2026-11-02T10:00', invest=True))
        self.assertIn((repo + 'month-end-ledger.yml', {'mode': 'auto'}), self.jobs('2026-11-01T00:00', invest=True))
        self.assertEqual(ss.EXTERNAL_DISPATCH_TOKENS['jenny-smart/investment-system'],
                         'INVESTMENT_SYSTEM_DISPATCH_TOKEN')

    def test_investment_rows_start_disabled(self):
        rows = [r for r in ss.DEFAULT_ROWS if r[1].startswith('invest_')]
        self.assertEqual(len(rows), 10)
        self.assertFalse(any(r[0] for r in rows))
        self.assertEqual([k for k in self.keys('2026-11-16T10:00', invest=False) if k.startswith('invest_')], [])

    def test_op_system_performance_report(self):
        rows = [r for r in ss.DEFAULT_ROWS if r[1] == 'op_performance_report']
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0][0])  # 預設不啟用：設好 token、op-system 合併 scheduled_slot 版 workflow 後才勾選
        self.assertEqual(ss.system_name('op_performance_report'), 'op-system')
        self.assertEqual(ss.EXTERNAL_DISPATCH_TOKENS['jenny-smart/op-system'], 'OP_SYSTEM_DISPATCH_TOKEN')
        rules = ss.default_rules()
        for r in rules:
            if r.key == 'op_performance_report':
                r.enabled = True
        plan = lambda v: [(w, i) for w, i, k in self.full(v, rules=rules) if k == 'op_performance_report']
        wf = 'jenny-smart/op-system:performance-report.yml'
        for slot in ('2026-11-18T00:20', '2026-11-18T08:10', '2026-11-18T18:10'):
            self.assertEqual(plan(slot), [(wf, {})])
        self.assertEqual(plan('2026-11-18T12:00'), [])

    def test_salary_system_create_period(self):
        rows = [r for r in ss.DEFAULT_ROWS if r[1] == 'salary_create_period']
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0][0])  # 預設不啟用：設好 token、停掉 GAS Trigger 後才勾選
        self.assertEqual(ss.system_name('salary_create_period'), 'salary-system')
        self.assertEqual(ss.EXTERNAL_DISPATCH_TOKENS['jenny-smart/salary-system'], 'SALARY_SYSTEM_DISPATCH_TOKEN')
        rules = ss.default_rules()
        for r in rules:
            if r.key == 'salary_create_period':
                r.enabled = True
        plan = lambda v: [(w, i) for w, i, k in self.full(v, rules=rules) if k == 'salary_create_period']
        wf = 'jenny-smart/salary-system:scheduler.yml'
        self.assertEqual(plan('2026-11-10T10:00'),
                         [(wf, {'period': '202611-1', 'region': '', 'action': 'create_period'})])
        self.assertEqual(plan('2026-11-25T10:00'),
                         [(wf, {'period': '202611-2', 'region': '', 'action': 'create_period'})])
        self.assertEqual(plan('2026-10-10T10:00'),  # 國定假日照跑
                         [(wf, {'period': '202610-1', 'region': '', 'action': 'create_period'})])
        self.assertEqual(plan('2026-11-10T17:10'), [])
        self.assertEqual(plan('2026-11-11T10:00'), [])

    def test_retired_investment_rows_do_not_run(self):
        row = [True, 'invest_fund_freeze', '舊', '00:30~23:30 每小時', '每月', '1-7', '照跑', ss.MODE_DIRECT, '']
        rule = ss.parse_row(row)
        self.assertTrue(rule.errors and '已停用' in rule.errors[0])
        self.assertEqual(m.plan(dt.datetime(2026, 11, 6, 1, 30, tzinfo=m.TZ), rules=[rule], is_workday=workday), [])

    def test_system_name(self):
        self.assertEqual(ss.system_name('notify'), 'tool-system')
        self.assertEqual(ss.system_name('weekend_reminder'), 'order-system')
        self.assertEqual(ss.system_name('invest_fund_nav'), 'investment-system')
        self.assertEqual(ss.system_name('nope'), '')
        self.assertEqual(ss.HEADER[9], '系統名稱')
        self.assertEqual(ss.with_system(ss.DEFAULT_ROWS[0])[9], 'tool-system')
        # 多一欄不影響解析
        self.assertEqual(ss.parse_row(ss.with_system(ss.DEFAULT_ROWS[0])).errors, [])

    def test_ensure_sheet_fills_system_column_without_touching_filled_cells(self):
        from unittest.mock import MagicMock
        service = MagicMock()
        values = service.spreadsheets.return_value.values.return_value
        service.spreadsheets.return_value.get.return_value.execute.return_value = {
            'sheets': [{'properties': {'title': ss.SHEET_NAME}}]}
        existing = [[r[1]] + r[2:7] for r in ss.DEFAULT_ROWS]
        existing.insert(2, [])  # 中間一列空白
        responses = {
            f"'{ss.SHEET_NAME}'!B2:G": {'values': existing},
            f"'{ss.SHEET_NAME}'!J1:J{len(existing) + 1}": {'values': [[], ['自訂名稱']]},
            f"'{ss.SHEET_NAME}'!1:1": {'values': [ss.HEADER + ['程式限制', '原因', ss.RECORD_HEADER]]},
            f"'{ss.SHEET_NAME}'!M1:M{len(existing) + 1}": {'values': [[ss.RECORD_HEADER], [False]]},
        }
        values.get.side_effect = lambda spreadsheetId, range: MagicMock(
            execute=MagicMock(return_value=responses[range]))
        logs = []
        self.assertFalse(ss.ensure_sheet(service, 'sid', log=logs.append))
        values.append.assert_not_called()
        cells = {d['range']: d['values'][0][0] for call in values.batchUpdate.call_args_list
                 for d in call.kwargs['body']['data']}
        record = cells
        self.assertFalse([r for r in record if '!K' in r or '!L' in r])  # 自訂欄位不動
        self.assertNotIn(f"'{ss.SHEET_NAME}'!M1", record)  # 已有標題
        self.assertNotIn(f"'{ss.SHEET_NAME}'!M2", record)  # 已取消勾選不改
        self.assertNotIn(f"'{ss.SHEET_NAME}'!M4", record)  # 空白列
        self.assertIs(record[f"'{ss.SHEET_NAME}'!M3"], True)
        self.assertEqual(cells[f"'{ss.SHEET_NAME}'!J1"], '系統名稱')
        self.assertNotIn(f"'{ss.SHEET_NAME}'!J2", cells)   # 已填「自訂名稱」不改
        self.assertNotIn(f"'{ss.SHEET_NAME}'!J4", cells)   # 空白列
        self.assertEqual(cells[f"'{ss.SHEET_NAME}'!J3"], 'tool-system')
        last = len(existing) + 1
        self.assertEqual(cells[f"'{ss.SHEET_NAME}'!J{last - 3}"], 'investment-system')
        self.assertEqual(cells[f"'{ss.SHEET_NAME}'!J{last - 2}"], 'salary-system')
        self.assertEqual(cells[f"'{ss.SHEET_NAME}'!J{last - 1}"], 'salary-system')
        self.assertEqual(cells[f"'{ss.SHEET_NAME}'!J{last}"], 'op-system')

    def test_cross_repo_dispatch_uses_repo_token(self):
        calls=[]
        def api(path, payload=None, repo='', token=''):
            calls.append((path, payload, repo, token))
            return {'workflow_runs':[]} if payload is None else {}
        jobs=[('jenny-smart/order-system:weekend-reminder-schedule.yml', {}, 'weekend_reminder'),
              ('scheduled_daily.yml', {'target':'notify'}, 'notify')]
        slot=self._run_main(jobs, api, {'ORDER_SYSTEM_DISPATCH_TOKEN':'tok'})
        sent=[(path, payload, repo, token) for path, payload, repo, token in calls if payload is not None]
        self.assertEqual(sent[0], ('/actions/workflows/weekend-reminder-schedule.yml/dispatches',
                                   {'ref':'main','inputs':{'scheduled_slot':slot+'-weekend_reminder'}},
                                   'jenny-smart/order-system', 'tok'))
        self.assertEqual(sent[1][2:], ('', ''))

    def test_missing_cross_repo_token_does_not_block_other_jobs(self):
        calls=[]
        def api(path, payload=None, repo='', token=''):
            calls.append((path, payload, repo))
            return {'workflow_runs':[]} if payload is None else {}
        jobs=[('jenny-smart/order-system:weekend-reminder-schedule.yml', {}, 'weekend_reminder'),
              ('scheduled_daily.yml', {'target':'notify'}, 'notify')]
        with patch.dict('os.environ', {'ORDER_SYSTEM_DISPATCH_TOKEN':''}), self.assertRaises(SystemExit):
            self._run_main(jobs, api)
        self.assertEqual([repo for _p, payload, repo in calls if payload is not None], [''])

    def test_cross_repo_failure_does_not_block_other_jobs(self):
        calls=[]
        def api(path, payload=None, repo='', token=''):
            if repo:
                raise RuntimeError('HTTP 403')
            calls.append(path)
            return {'workflow_runs':[]} if payload is None else {}
        jobs=[('jenny-smart/order-system:weekend-reminder-schedule.yml', {}, 'weekend_reminder'),
              ('scheduled_daily.yml', {'target':'notify'}, 'notify')]
        with self.assertRaises(SystemExit):
            self._run_main(jobs, api, {'ORDER_SYSTEM_DISPATCH_TOKEN':'tok'})
        self.assertTrue(any(path.endswith('/dispatches') for path in calls))

    def test_cloud_clock_skew(self):
        self.assertEqual(m.scheduled_time(1790755153).isoformat(), "2026-09-30T16:00:00+08:00")
        for text in ["2026-10-01T00:00", "2026-10-01T01:10", "2026-10-01T00:20", "2026-10-01T02:00"]:
            target=dt.datetime.fromisoformat(text).replace(tzinfo=m.TZ)
            for offset in [-120,-47,0,45,120]:
                self.assertEqual(m.scheduled_time(int(target.timestamp())+offset),target)
            with self.assertRaises(ValueError): m.scheduled_time(int(target.timestamp())+121)

    def test_delivery_window_and_same_day_catchup(self):
        slot=dt.datetime(2026,9,30,10,0,tzinfo=m.TZ)
        for minutes in [-30, -15, 0, 15, 30, 31, 90, 600]:
            m.validate_delivery(slot, slot+dt.timedelta(minutes=minutes))
        with self.assertRaises(SystemExit):
            m.validate_delivery(slot, slot-dt.timedelta(minutes=31))
        with self.assertRaises(SystemExit):
            m.validate_delivery(slot, slot+dt.timedelta(days=1))

    def test_stale_timestamp_is_rejected(self):
        with patch('sys.argv',['cloud_schedule','--timestamp','600']), patch.object(m,'api') as api:
            with self.assertRaises(SystemExit): m.main()
            api.assert_not_called()

if __name__=='__main__': unittest.main()


def test_yearly_frequency_work_calendar_dec_25_to_31():
    from datetime import date, datetime

    from tools.scheduling import schedule_settings as ss

    rule = next(r for r in ss.default_rules() if r.key == "work_calendar_yearly")
    assert rule.freq == "每年" and not rule.errors
    assert ss.FUNCTIONS["work_calendar_yearly"][0] == "jenny-smart/order-system:work-calendar-yearly.yml"
    workday = lambda d: d.weekday() < 5  # noqa: E731
    assert ss.matches_day(rule, date(2027, 12, 25), workday)      # 週六也照跑
    assert ss.matches_day(rule, date(2027, 12, 31), workday)
    assert not ss.matches_day(rule, date(2027, 12, 24), workday)
    assert not ss.matches_day(rule, date(2028, 1, 1), workday)
    assert not ss.matches_day(rule, date(2027, 11, 25), workday)  # 只有 12 月
    assert [r.key for r in ss.due([rule], datetime(2027, 12, 25, 9, 0), workday)] == ["work_calendar_yearly"]


def test_yearly_dates_parsing_and_validation():
    from datetime import date

    from tools.scheduling import schedule_settings as ss

    assert ss.year_dates("12/25-31", 2027)[-1] == date(2027, 12, 31)
    assert ss.year_dates("1/1,12/25", 2027) == [date(2027, 1, 1), date(2027, 12, 25)]
    bad = ss.parse_row([True, "work_calendar_yearly", "x", "09:00", "每年", "25", "照跑", ss.MODE_DIRECT])
    assert any("月/日" in e for e in bad.errors)
