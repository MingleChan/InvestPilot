"""AKShare 1.21.3 contract samples, not actual market data or rights checks."""
import json,tempfile,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock,patch
from investpilot.data.domain import CST, normalized, stamp,UTC
from investpilot.data.providers import ak, capabilities, AKFailure, ak_call
from investpilot.server.application import Service
from investpilot.data.store import Store
I='SSE:600000:stock';D='2026-10-08';F='2025-12-31'
class Table:
    def __init__(self,rows,cols=None):self._rows=rows;self.columns=cols or (list(rows[0]) if rows else []);self.empty=not rows
    def iterrows(self):return enumerate(self._rows)
def quote(code='600000',date=D,volume='12',**kw):return {'日期':date,'股票代码':code,'开盘':'12','收盘':'13','最高':'14','最低':'11','成交量':volume,**kw}
def financial(code='600000',sym='600000.SH',date=F,**kw):return {'SECUCODE':sym,'SECURITY_CODE':code,'REPORT_DATE':date,'PARENTNETPROFIT':'45257000000','TOTALOPERATEREVE':'100000000000',**kw}
class AKContracts(unittest.TestCase):
    def test_prioritizes_akshare_but_preserves_baostock(self):
        self.assertEqual(capabilities(I,'quote'),['akshare','baostock']);self.assertEqual(capabilities(I,'financial'),['akshare','baostock']);self.assertEqual(capabilities(I,'calendar'),['sse-calendar','akshare','baostock']);self.assertNotIn('akshare',capabilities('SZSE:510300:etf','quote'))
    def test_daily_unadjusted_volume_lots_to_shares(self):
        a=Mock();a.stock_zh_a_hist_em.return_value=Table([quote()]);r=ak(a,I,'quote',D);self.assertEqual(r['status'],'available');a.stock_zh_a_hist_em.assert_called_once_with(symbol='600000',period='daily',start_date='20261008',end_date='20261008',adjust='');row=r['records'][0];self.assertEqual(row['data']['volume'],'1200');self.assertEqual(row['original']['成交量'],'12');self.assertEqual(row['original']['volume_unit'],'手');normalized(row,stamp(datetime(2026,12,31,tzinfo=UTC)),'network','akshare')
    def test_new_stock_requires_exchange_identity(self):
        a=Mock();a.stock_info_sz_name_code.return_value=Table([{'A股代码':'000002'}]);a.stock_zh_a_hist_em.return_value=Table([quote(code='000002')]);x=ak(a,'SZSE:000002:stock','quote',D);self.assertEqual(x['status'],'available');a.stock_info_sz_name_code.assert_called_once_with(symbol='A股列表');self.assertIn('szse.cn',x['records'][0]['original']['identity_ref'])
        a=Mock();a.stock_info_sh_name_code.return_value=Table([{'证券代码':'600000'}]);r=ak(a,'SSE:000002:stock','quote',D);self.assertEqual(r['status'],'unknown');a.stock_zh_a_hist_em.assert_not_called()
    def test_mismatch_duplicates_and_missing_columns_rejected(self):
        for rows in ([quote(code='600001')],[quote(),quote()],[{'日期':D}],[quote(date='broken')]):
            with self.subTest(rows=rows):
                a=Mock();a.stock_zh_a_hist_em.return_value=Table(rows);
                with self.assertRaises(AKFailure):ak(a,I,'quote',D)
    def test_zero_volume_and_historical_empty_unknown(self):
        for rows in ([quote(volume='0')],[],[quote(date='2026-10-09')]):
            a=Mock();a.stock_zh_a_hist_em.return_value=Table(rows);r=ak(a,I,'quote',D);self.assertEqual(r['status'],'unknown');self.assertEqual(r['records'],[])
    def test_current_before_close_never_calls_provider(self):
        a=Mock()
        with patch('investpilot.data.providers.now',return_value=datetime(2026,10,8,11,10,tzinfo=CST)):
            r=ak(a,I,'quote',D);self.assertEqual(r['status'],'pending');a.stock_zh_a_hist_em.assert_not_called()
    def test_financial_report_scope_and_availability(self):
        a=Mock();a.stock_financial_analysis_indicator_em.return_value=Table([financial()]);r=ak(a,I,'financial',F);self.assertEqual(r['status'],'available');a.stock_financial_analysis_indicator_em.assert_called_once_with(symbol='600000.SH',indicator='按报告期');self.assertEqual(len(r['records']),2);self.assertNotIn('published_date',r['records'][0]);self.assertEqual(r['records'][0]['data']['value'],'45257000000');self.assertEqual(r['records'][0]['data']['unit'],'CNY');row=normalized(r['records'][0],stamp(datetime(2026,12,31,tzinfo=UTC)),'network','akshare');self.assertIsNone(row['published_date']);self.assertEqual(row['available_at'],row['fetched_at'])
    def test_financial_negative_and_publication_date(self):
        a=Mock();a.stock_financial_analysis_indicator_em.return_value=Table([financial(PARENTNETPROFIT='-9000',TOTALOPERATEREVE='nan',NOTICE_DATE='2026-03-29')]);r=ak(a,I,'financial',F);self.assertEqual(len(r['records']),1);self.assertEqual(r['records'][0]['published_date'],'2026-03-29');self.assertEqual(r['records'][0]['data']['value'],'-9000')
    def test_financial_identity_period_duplicate_failure(self):
        for rows in ([financial(sym='600000.SZ')],[financial(),financial()],[financial(NOTICE_DATE='2024-01-01')],[financial(NOTICE_DATE='2040-01-01')],[financial(PARENTNETPROFIT='bogus')]):
            with self.subTest(rows=rows):
                a=Mock();a.stock_financial_analysis_indicator_em.return_value=Table(rows)
                with self.assertRaises(AKFailure):ak(a,I,'financial',F)
    def test_calendar_only_positive_evidence(self):
        a=Mock();a.calendar_trade_date_hist_sina.return_value=Table([{'trade_date':'2026-10-08'}]);r=ak(a,I,'calendar',D);self.assertIs(r['records'][0]['data']['is_open'],True);r=ak(a,I,'calendar','2026-10-02');self.assertEqual(r['status'],'unknown');self.assertEqual(r['records'],[])
    def test_429_denial_not_silent_fallback(self):
        a=Mock();e=Exception('sensitive upstream detail');e.response=Mock(status_code=429);a.stock_zh_a_hist_em.side_effect=e
        with self.assertRaises(AKFailure) as got:ak(a,I,'quote',D)
        self.assertIn('HTTP 429',str(got.exception));self.assertNotIn('sensitive',str(got.exception));a.stock_zh_a_hist_em.assert_called_once()
    def test_akshare_api_requires_authorized_research(self):
        with tempfile.TemporaryDirectory() as tmp:
            loader=Mock();service=Service(Store(Path(tmp)/'evidence.sqlite3'),loader=loader);h={'host':'localhost:8785','content-type':'application/json','x-investpilot-token':service.token};q=dict(instrument=I,kind='quote',date=D,provider='akshare',authorized=True,academic=False)
            status,r=service.dispatch('POST','/api/data/refresh',{},h,json.dumps(q).encode(),{h['host']});self.assertEqual(status,422);loader.assert_not_called()
if __name__=='__main__':unittest.main()
