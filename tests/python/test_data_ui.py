"""Real local HTTP and Chromium; synthetic authorized-file inputs in a fresh temp dir."""
import unittest,tempfile,sys,os,subprocess,json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[2]
class DataBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.proc=subprocess.Popen([sys.executable,'-m','investpilot','serve','--workspace','data','--port','0','--no-browser'],cwd=ROOT,env={**os.environ,'INVESTPILOT_DATA_DIR':cls.tmp.name},stdout=subprocess.PIPE,text=True);cls.url=cls.proc.stdout.readline().strip().split()[-1]
        cls.pw=sync_playwright().start();cls.b=cls.pw.chromium.launch(executable_path=os.environ.get('INVESTPILOT_CHROMIUM'),args=['--no-sandbox','--disable-dev-shm-usage'])
    @classmethod
    def tearDownClass(cls):cls.b.close();cls.pw.stop();cls.proc.terminate();cls.proc.wait(timeout=5);cls.proc.stdout.close();cls.tmp.cleanup()
    def test_file_to_data_to_offline_and_schema_rejection(self):
        p=self.b.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);self.addCleanup(p.close)
        outbound=[];p.on('request',lambda req:outbound.append(req.url));p.goto(self.url)
        expect(p.get_by_role('heading',name='金融数据工作台')).to_be_visible();expect(p.get_by_text('未知',exact=True)).to_be_visible()
        row=dict(source='合成 QA',source_ref='file:local.json',instrument='SSE:600000:stock',kind='quote',date='2025-06-30',data={'close':'14.57','suspended':False,'adjustment':'unadjusted'})
        def upload(v):
            p.get_by_label('选择 JSON 文件').set_input_files({'name':'local.json','mimeType':'application/json','buffer':json.dumps(v).encode()});p.get_by_role('button',name='校验并导入').click()
        p.get_by_label('我已获准本地使用文件中的数据').check();upload({'schema_version':999,'records':[row]});expect(p.get_by_role('alert')).to_contain_text('不支持')
        upload({'schema_version':1,'records':[row]});expect(p.get_by_text('14.57',exact=True).first).to_be_visible();expect(p.locator('.status')).to_have_text('可用')
        p.get_by_label('查询日期').fill('2025-07-01');expect(p.locator('.status')).to_have_text('历史快照／待更新');expect(p.get_by_text('14.57',exact=True).first).to_be_visible()
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'));p.get_by_role('link',name='进入虚构演示').click();expect(p.get_by_role('heading',name='今日首页')).to_be_visible();p.get_by_role('link',name='打开数据工作台').click();expect(p.get_by_role('heading',name='金融数据工作台')).to_be_visible();self.assertTrue(all(u.startswith(self.url.rsplit('/data',1)[0]+'/') for u in outbound))

    def test_akshare_primary_explicit_authorization_and_calendar(self):
        p=self.b.new_page(viewport={'width':1280,'height':820});self.addCleanup(p.close)
        p.goto(self.url);sample=p.get_by_role('button',name='试查 AKShare 历史日线 →');expect(sample).to_be_visible();sample.click()
        expect(p.get_by_label('联网来源')).to_have_value('akshare');expect(p.get_by_label('查询日期')).to_have_value('2026-10-08');button=p.get_by_role('button',name='联网更新');expect(button).to_be_disabled();p.get_by_label('我有权使用该来源，允许联网查询此标的').check();expect(button).to_be_disabled();p.get_by_label('已确认本次属于本人获准的学术研究及上游使用范围').check();expect(button).to_be_enabled()
        # Authorization never transfers to another asset. Do not click refresh.
        p.get_by_label('标的标识').fill('SZSE:000002:stock');expect(p.get_by_label('联网来源')).to_have_value('akshare');expect(button).to_be_disabled()
        p.get_by_role('button',name='第一次用？试查一个已公布的休市日 →').click();expect(p.get_by_label('联网来源')).to_have_value('sse-calendar');expect(button).to_be_disabled()
