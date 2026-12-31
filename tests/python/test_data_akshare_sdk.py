"""Actual pinned SDK execution over synthetic HTTP fixtures; no upstream access."""
import importlib,importlib.util,unittest
from unittest.mock import Mock,patch
from investpilot.data.providers import ak as adapt
from investpilot.data.domain import normalized,stamp,now
@unittest.skipUnless(importlib.util.find_spec('akshare'),'optional AKShare SDK not installed')
class SDKMapping(unittest.TestCase):
    def setUp(self):
        import akshare
        self.ak=akshare
        self.assertEqual(akshare.__version__,'1.21.3')
    def test_stock_quote_through_pinned_sdk(self):
        m=importlib.import_module('akshare.stock.quote.stock_hist_em');reply=Mock();reply.json.return_value={'data':{'klines':['2026-10-08,12.00,13.00,14.00,11.00,12,15000,2,3,1,0.1']}}
        with patch.object(m.http,'get',return_value=reply) as call:
            v=adapt(self.ak,'SSE:600000:stock','quote','2026-10-08');self.assertEqual(v['status'],'available');self.assertEqual(v['records'][0]['data']['volume'],'1200');call.assert_called_once();normalized(v['records'][0],stamp(now()),'network','akshare')
    def test_finance_through_pinned_sdk(self):
        m=importlib.import_module('akshare.stock.issue.stock_finance_sina');reply=Mock();reply.json.return_value={'result':{'data':[dict(SECUCODE='600000.SH',SECURITY_CODE='600000',REPORT_DATE='2025-12-31',PARENTNETPROFIT=1234,TOTALOPERATEREVE=4567,NOTICE_DATE='2026-03-29')]}}
        with patch.object(m.http,'get',return_value=reply) as call:
            v=adapt(self.ak,'SSE:600000:stock','financial','2025-12-31');self.assertEqual(v['status'],'available');self.assertEqual(len(v['records']),2);call.assert_called_once()
