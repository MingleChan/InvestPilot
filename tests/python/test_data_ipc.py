"""Regression for Windows non-UTF-8 pipe encoding; no live provider required."""
import os
import json
import tempfile
import subprocess
from pathlib import Path
import unittest
from unittest.mock import patch
from investpilot.data.providers import fetch

I='SSE:600000:stock'
class AdapterWireTests(unittest.TestCase):
    def test_real_subprocess_ignores_ambient_codepage(self):
        # Unknown calendar year reliably exercises the actual adapter subprocess
        # and Chinese JSON response without a network or an SDK dependency.
        for encoding in ('utf-8','gbk','cp1252'):
            with self.subTest(encoding=encoding), patch.dict(os.environ,{'PYTHONIOENCODING':encoding,'PYTHONUTF8':'0'}):
                v=fetch('sse-calendar',I,'calendar','2030-01-01')
                self.assertEqual(v['status'],'unknown')
                self.assertEqual(v['detail'],'该年份不在已登记的上交所公告范围')
                self.assertEqual(v['records'],[])
    def test_real_child_errors_return_unicode_json(self):
        # The same subprocess transport is used for provider exceptions.
        for encoding in ('gbk','cp1252'):
            with self.subTest(encoding=encoding), patch.dict(os.environ,{'PYTHONIOENCODING':encoding,'PYTHONUTF8':'0'}):
                v=fetch('unknown-adapter',I,'calendar','2030-01-01')
                self.assertEqual(v['status'],'error')
                self.assertIn('源服务、网络或格式异常',v['detail'])
                self.assertEqual(v['records'],[])
    def test_service_refresh_records_unknown_not_typeerror(self):
        from investpilot.server.application import Service
        from investpilot.data.store import Store
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'PYTHONIOENCODING':'gbk','PYTHONUTF8':'0'}):
            service=Service(Store(Path(tmp)/'evidence.sqlite3'))
            host='localhost:8785'
            headers={'host':host,'content-type':'application/json','x-investpilot-token':service.token}
            request=dict(instrument=I,kind='calendar',date='2030-01-01',provider='sse-calendar',authorized=True)
            status,body=service.dispatch('POST','/api/data/refresh',{},headers,json.dumps(request).encode('utf-8'),{host})
            self.assertEqual(status,200)
            self.assertEqual(body['state']['status'],'unknown')
            self.assertEqual(body['receipt']['inserted'],0)
            self.assertIn('该年份不在',body['state']['attempts'][0]['detail'])

    def test_truncated_malformed_empty_and_missing_output_are_errors(self):
        for stdout in (None,b'',b'{',b'\xff',b'[]',b'0',b'x'*2_000_001):
            with self.subTest(prefix=repr(stdout)[:80]), patch('investpilot.data.providers.subprocess.run',return_value=subprocess.CompletedProcess([],0,stdout,b'')):
                v=fetch('sse-calendar',I,'calendar','2030-01-01')
                self.assertEqual(v['status'],'error')
                self.assertEqual(v['records'],[])
                self.assertIn('适配器异常退出',v['detail'])
    def test_error_and_timeout_remain_error(self):
        with patch('investpilot.data.providers.subprocess.run',return_value=subprocess.CompletedProcess([],1,b'{"status":"available"}',b'')):
            self.assertEqual(fetch('sse-calendar',I,'calendar','2030-01-01')['status'],'error')
        with patch('investpilot.data.providers.subprocess.run',side_effect=subprocess.TimeoutExpired([],25)):
            self.assertIn('25 秒',fetch('sse-calendar',I,'calendar','2030-01-01')['detail'])

if __name__=='__main__':unittest.main()
