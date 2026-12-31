"""Product navigation, appearance and isolation exercised via actual rendered entry points."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PATHS = ["assets", "research", "funds", "monitor", "lab", "strategies", "review", "data"]


class WorkspaceChrome(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        proc = subprocess.Popen(
            [sys.executable, "-m", "investpilot", "serve", "--port", "0", "--no-browser"],
            cwd=ROOT, stdout=subprocess.PIPE, text=True, env={**os.environ, "INVESTPILOT_DATA_DIR": tmp.name},
        )
        def shutdown():
            proc.terminate()
            proc.wait(timeout=10)
            proc.stdout.close()
        cls.addClassCleanup(shutdown)
        cls.origin = proc.stdout.readline().split()[-1].rsplit("/", 1)[0]
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(executable_path=os.environ.get("INVESTPILOT_CHROMIUM"),
                                         args=["--no-sandbox", "--disable-dev-shm-usage"])
        cls.addClassCleanup(cls.browser.close)

    def page(self, width, scheme):
        context = self.browser.new_context(viewport={"width":width, "height":850}, color_scheme=scheme)
        self.addCleanup(context.close)
        return context.new_page()

    def test_all_business_entries_keep_order_position_active_state_and_manual_theme(self):
        page = self.page(1280, "dark")
        page.goto(self.origin + "/data")
        page.get_by_role("button", name="切换浅色主题").click()
        geometry = None
        for route in PATHS:
            page.get_by_role("navigation", name="工作区", exact=True).locator(f'a[href="/{route}"]').click()
            nav = page.locator("#ip-global-nav")
            expect(nav.locator('[aria-current=page]')).to_have_attribute("href", "/" + route)
            self.assertEqual(nav.locator("a").evaluate_all("els => els.map(e => e.pathname.slice(1))"), PATHS)
            box = nav.bounding_box()
            self.assertIsNotNone(box)
            if geometry: self.assertEqual(box, geometry)
            geometry = box
            self.assertEqual(page.locator("html").get_attribute("data-theme"),"light")

    def test_mobile_keyboard_dismiss_and_separate_demo(self):
        page = self.page(360, "dark")
        page.goto(self.origin + "/")
        expect(page.locator("html")).to_have_attribute("data-theme","dark")
        expect(page.locator("h1")).to_have_text("今日首页")
        switch = page.locator('[aria-controls="ip-global-nav"]')
        switch.focus(); page.keyboard.press("Enter")
        expect(switch).to_have_attribute("aria-expanded","true")
        page.keyboard.press("Escape")
        expect(switch).to_be_focused()
        expect(page.locator("#ip-global-nav")).to_be_hidden()
        page.get_by_role("link", name="打开数据工作台").click()
        expect(page.locator("h1")).to_have_text("金融数据工作台")
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def test_standalone_demo_never_links_to_unavailable_live_workspaces(self):
        page = self.page(390, "dark")
        requests = []
        page.on("request", lambda r: requests.append(r.url) if r.url.startswith(("http:", "https:")) else None)
        page.goto((ROOT / "dist/InvestPilot.html").as_uri())
        expect(page.get_by_role("heading", name="今日首页")).to_be_visible()
        self.assertEqual(page.locator('#ip-global-nav, a[href="/data"]').count(), 0)
        bottom = page.locator("nav.mobileNav")
        expect(bottom.locator("button")).to_have_count(5)
        expect(bottom.locator('[aria-current=page]')).to_have_text("首页")
        bottom.get_by_role("button", name="我的", exact=True).click()
        expect(bottom.locator('[aria-current=page]')).to_have_text("我的")
        page.get_by_role("button", name="自选关注").click()
        expect(bottom.locator('[aria-current=location]')).to_have_text("我的")
        expect(bottom.locator("button[aria-current]")).to_have_count(1)
        self.assertEqual(requests,[])
