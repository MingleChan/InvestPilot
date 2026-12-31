"""Optional: INVESTPILOT_CHROMIUM=/path/to/chromium python3 -m unittest discover -s tests -p test_browser.py"""
import os, tempfile, unittest, threading
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[2]
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
class Smoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(ROOT/'dist')))
        threading.Thread(target=cls.srv.serve_forever,daemon=True).start()
        cls.url='http://127.0.0.1:'+str(cls.srv.server_port)
        cls.pw=sync_playwright().start()
        cls.browser=cls.pw.chromium.launch(executable_path=os.environ.get('INVESTPILOT_CHROMIUM') or None,args=['--no-sandbox','--disable-dev-shm-usage'])
    @classmethod
    def tearDownClass(cls):cls.browser.close();cls.pw.stop();cls.srv.shutdown();cls.srv.server_close()
    def page(self,**opts):
        c=self.browser.new_context(**opts);self.addCleanup(c.close);return c.new_page()
    def test_standalone_offline_no_http(self):
        p=self.page(viewport={'width':1280,'height':800});calls=[];p.on('request',lambda r:calls.append(r.url));p.goto((ROOT/'dist/InvestPilot.html').as_uri());self.assertTrue(p.get_by_role('heading',name='今日首页').is_visible());p.get_by_role('button',name='自选关注',exact=True).click();expect(p.get_by_role('heading',name='自选关注')).to_be_visible();self.assertFalse([x for x in calls if x.startswith(('http:','https:'))])
    def test_filters_detail_and_watch(self):
        p=self.page(viewport={'width':1280,'height':800});p.goto(self.url+'/#opportunities');p.get_by_role('button',name='ETF',exact=True).click();self.assertEqual(p.locator('.assetCard').count(),1);p.locator('.assetCard').click();p.get_by_role('button',name='移出自选').click();p.keyboard.press('Escape');p.get_by_role('button',name='自选关注',exact=True).click();self.assertEqual(p.locator('.assetCard').count(),0);p.reload();self.assertEqual(p.locator('.assetCard').count(),0)
    def test_small_navigation_and_theme(self):
        p=self.page(viewport={'width':375,'height':667},is_mobile=True,has_touch=True);p.goto(self.url);self.assertEqual(p.locator('nav.mobileNav button:visible').count(),5);p.get_by_role('button',name='切换深色主题').click();p.reload();self.assertEqual(p.locator('html').get_attribute('data-theme'),'dark');p.get_by_role('button',name='我的',exact=True).click();p.get_by_role('button',name='监控中心',exact=True).click();expect(p.get_by_role('heading',name='监控中心')).to_be_visible();self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))
    def test_partial_import_cancel_then_confirm(self):
        p=self.page(viewport={'width':1280,'height':800});p.goto(self.url+'/#assets')
        def preview():
            p.get_by_role('button',name='添加持仓').click();p.get_by_role('button',name='CSV 导入',exact=True).click();p.get_by_role('button',name='填入虚构示例').click();p.get_by_role('button',name='预览持仓').click()
        preview();p.get_by_role('button',name='取消',exact=True).click();self.assertEqual(p.locator('tbody tr').count(),3)
        preview();p.get_by_role('button',name='确认导入').click();self.assertEqual(p.locator('tbody tr').count(),5);p.reload();self.assertEqual(p.locator('tbody tr').count(),5);self.assertTrue(p.get_by_text('估值不全',exact=False).is_visible() if p.get_by_text('估值不全',exact=False).count() else p.get_by_text('缺少 1 项估值；已知合计',exact=False).is_visible())
if __name__=='__main__': unittest.main()
