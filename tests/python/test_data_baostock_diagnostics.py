"""Deterministic BaoStock errors are transparent, never treated as valid data."""
import io,json,unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import Mock,patch
from investpilot.data.providers import BaoFailure,bao,rows,fetch,child

I='SSE:600000:stock';D='2026-10-02'
def response(code):return SimpleNamespace(error_code=str(code),error_msg='不应透传的外部任意文字')
class Rows:
    fields=['calendar_date','is_trading_day']
    def __init__(self,items,error_after=None):self.error_code='0';self.items=list(items);self.error_after=error_after;self.index=0
    def next(self):
        if self.index<len(self.items):self.index+=1;return True
        if self.error_after:self.error_code=self.error_after
        return False
    def get_row_data(self):return self.items[self.index-1]
class Diagnostics(unittest.TestCase):
    def test_login_fail_includes_original_code_no_query(self):
        for code,desc in [('10002007','网络接收错误'),('10001011','黑名单用户'),('10001004','客户端版本过期'),('99999999','未识别错误码')]:
            with self.subTest(code=code):
                bs=Mock();bs.login.return_value=response(code)
                with self.assertRaises(BaoFailure) as got:bao(bs,I,'calendar',D)
                self.assertIn('登录失败',str(got.exception));self.assertIn(code,str(got.exception));self.assertIn(desc,str(got.exception));self.assertNotIn('不应透传',str(got.exception));bs.query_trade_dates.assert_not_called();bs.logout.assert_not_called()
    def test_query_failure_reports_stage_code_and_logout(self):
        bs=Mock();bs.login.return_value=response('0');bs.query_trade_dates.return_value=response('10004013')
        with self.assertRaisesRegex(BaoFailure,'交易日历查询失败：10004013'):bao(bs,I,'calendar',D)
        bs.logout.assert_called_once()
    def test_sdk_exception_is_stage_specific(self):
        bs=Mock();bs.login.side_effect=OSError('secret raw message')
        with self.assertRaises(BaoFailure) as got:bao(bs,I,'calendar',D)
        self.assertIn('登录失败',str(got.exception));self.assertIn('OSError',str(got.exception));self.assertNotIn('secret',str(got.exception))
    def test_partial_result_failure_never_returns_partial_rows(self):
        with self.assertRaisesRegex(BaoFailure,'交易日历读取失败：10002004'):rows(Rows([[D,'0']],error_after='10002004'),stage='交易日历')
    def test_field_mismatch_remains_rejected(self):
        with self.assertRaisesRegex(BaoFailure,'交易日历校验失败'):rows(Rows([[D]]),stage='交易日历')
    def test_success_calendar_still_passes_identity_and_closed(self):
        bs=Mock();bs.login.return_value=response('0');bs.query_trade_dates.return_value=Rows([[D,'0']]);bs.logout.side_effect=OSError()
        r=bao(bs,I,'calendar',D);self.assertEqual(r['status'],'available');self.assertIs(r['records'][0]['data']['is_open'],False)
        bs.query_trade_dates.assert_called_once_with(start_date=D,end_date=D)
    def test_empty_success_does_not_mean_no_risk(self):
        bs=Mock();bs.login.return_value=response('0');bs.query_trade_dates.return_value=Rows([])
        r=bao(bs,I,'calendar',D);self.assertEqual(r['status'],'unknown');self.assertEqual(r['records'],[])
    def test_bad_code_not_echoed(self):
        bs=Mock();bs.login.return_value=response('bad raw text token')
        with self.assertRaises(BaoFailure) as got:bao(bs,I,'calendar',D)
        self.assertIn('未返回有效错误码',str(got.exception));self.assertNotIn('token',str(got.exception))
    def test_child_error_transmitted_as_utf8_result(self):
        class Wire:
            def __init__(self,initial=b''):self.buffer=io.BytesIO(initial)
        stdin=Wire(json.dumps(['baostock',I,'calendar',D]).encode());stdout=Wire()
        with patch('investpilot.data.providers.sys.stdin',stdin),patch('investpilot.data.providers.sys.stdout',stdout),patch('investpilot.data.providers.execute',side_effect=BaoFailure('登录','10002007 网络接收错误')):child()
        v=json.loads(stdout.buffer.getvalue().decode('utf-8'));self.assertEqual(v['status'],'error');self.assertIn('登录失败：10002007',v['detail']);self.assertEqual(v['records'],[])
if __name__=='__main__':unittest.main()
