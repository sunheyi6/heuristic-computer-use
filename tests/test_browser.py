import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from hcu import Unavailable, chrome
from hcu.browser import ACTIONS, observe, open_public, play


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.page.set_content("""
            <title>预约</title>
            <label>姓名<input></label>
            <select aria-label="城市"><option>广州</option><option value="BJ">北京</option></select>
            <button onclick="document.querySelector('output').textContent='已保存'">保存</button>
            <output></output>
        """)
        self.trace = []

    def test_same_view_in_teaching_and_execution(self):
        before = observe(self.page)
        policy = """
from datetime import datetime
def act(ui, task):
    controls = {c["name"]: c["ref"] for c in ui.view()["controls"]}
    ui.fill(controls["姓名"], task["name"])
    ui.select(controls["城市"], "北京")
    ui.click(controls["保存"])
    ui.wait(10)
    return [ui.view(), datetime.strptime("2024-02-29", "%Y-%m-%d").strftime("%m%d")]
"""
        after, date = play(self.page, policy, {"name": "小林"}, list(ACTIONS), self.trace)
        self.assertEqual(self.trace[0]["view"], before)
        self.assertEqual(after["title"], "预约")
        self.assertEqual([c["value"] for c in after["controls"][:2]], ["小林", "BJ"])
        self.assertIn("已保存", after["text"])
        self.assertEqual(date, "0229")

    def test_denied_action_has_no_effect(self):
        for instruction in ("ui.click(3)", "ui.tap(1,1)", "ui.fill(1, 'x')", "import os", "open('file')"):
            with self.subTest(instruction=instruction), self.assertRaises(RuntimeError):
                play(self.page, "def act(ui, task): ui.view(); " + instruction, {}, ["view"], self.trace)
        self.assertEqual(self.page.locator("output").inner_text(), "")
        self.assertEqual(self.page.locator("input").input_value(), "")

    def test_action_limits_and_stuck_policy(self):
        with patch("hcu.browser.MAX_ACTIONS", 1):
            with self.assertRaises(RuntimeError):
                play(self.page, "def act(ui, task): ui.view(); ui.view()", {}, ["view"], self.trace)
            self.assertEqual(len(self.trace), 1)
        with self.assertRaises(RuntimeError):
            play(self.page, "def act(ui, task): ui.wait(501)", {}, ["wait"], self.trace)
        with patch("hcu.browser.TIMEOUT", 0.5), self.assertRaises(RuntimeError):
            play(self.page, "def act(ui, task):\n    while True: pass", {}, [], self.trace)

    def test_chrome_plan_reads_visible_fields_and_allows_only_popup_controls(self):
        self.page.route(
            "https://app.example/**",
            lambda r: r.fulfill(
                content_type="text/html",
                body="""
            <button id="edit" onclick="document.title='changed'">Remove</button>
            <button aria-haspopup="true" id="menu" onclick="document.querySelector('a').hidden=false">Open</button>
            <a href="https://other.example/metrics?private=true#token" hidden>Overview</a>
            <input type="password" value="secret"><div class="metric">123</div>
            <div hidden class="metric">456</div>""",
            ),
        )
        self.page.goto("https://app.example/")

        def observe_step(**step):
            return self.page.evaluate(chrome.READ, dict(step, at="https://app.example"))

        self.assertIn("error", observe_step(menu="#edit"))
        self.assertNotEqual(self.page.title(), "changed")
        self.assertNotIn("target", observe_step(follow="a"))
        self.assertTrue(observe_step(menu="#menu")["opened"])
        self.assertEqual(observe_step(follow="a")["target"], "https://other.example/metrics")
        self.assertNotIn("data", observe_step(read={"key": ["input", "text"]}))
        fields = observe_step(read={"total": [".metric", "text"]})["data"]
        self.assertEqual(fields, {"path": "/", "total": "123"})
        self.assertIn(
            "error", self.page.evaluate(chrome.READ, dict(at="https://unexpected.example", menu="#menu"))
        )
        for plan in (
            "STEPS=[{'eval':'invalid'}]",
            "STEPS=[{'read':{'key':['input','value']}}]",
            "STEPS=make_steps()",
        ):
            with self.assertRaises(ValueError):
                chrome.plan(plan)

    def test_public_follow_only_uses_observed_same_origin_links(self):
        requests = []

        class Site(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                requests.append((self.command, self.path))
                if self.path in redirects:
                    self.send_response(302)
                    self.send_header("Location", redirects[self.path])
                else:
                    self.send_response(503 if self.path == "/down" else 200)
                    self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write((home if self.path == "/" else "<title>Done</title>").encode())

            do_POST = do_GET

        def serve():
            server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Site))
            thread = Thread(target=server.serve_forever, args=(0.05,))
            thread.start()
            self.addCleanup(thread.join)
            self.addCleanup(server.shutdown)
            return f"http://127.0.0.1:{server.server_port}"

        base, other = serve(), serve()
        redirects = {
            "/start": "/next#item",
            "/out": "/hop",
            "/hop": other + "/escaped",
            "/asset": other + "/tracking",
        }
        home = f"""
            <p>Item <a href="/start" onclick="fetch('/clicked')">Next</a></p>
            <a href="{other}/external">External</a>
            <a href="/out">Redirect</a>
            <a href="javascript:void(0)">Script</a>
            <a href="{base.replace("://", "://user@")}/secret">Credentials</a>
            <a href="/file" download>Download</a>
            <a href="/down">Offline</a>
            <form action="/submit"><button>Send</button></form>
            <script>fetch('/write', {{method:'POST'}}); document.forms[0].submit()</script>
            <img src="/asset">
        """
        open_public(self.page, base)
        self.page.wait_for_load_state("load")
        view = observe(self.page)
        controls = {c["name"]: c for c in view["controls"]}
        self.assertEqual(controls["Next"]["href"], base + "/start")
        self.assertIn("Item", controls["Next"]["context"])
        for name in ("Script", "Credentials", "Send"):
            self.assertEqual(controls[name]["href"], "")

        policy = "def act(ui, task): ui.view(); ui.follow(task['ref']); return ui.view()"

        def follow(name, actions=("view", "follow")):
            return play(self.page, policy, controls.get(name, {"ref": name}), list(actions), self.trace)

        with self.assertRaises(RuntimeError):
            follow("Next", ("view",))
        for name in (
            "External",
            "Redirect",
            "Script",
            "Credentials",
            "Download",
            "Send",
            999,
            base + "/guess",
        ):
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                follow(name)
        with self.assertRaises(Unavailable):
            follow("Offline")
        result = follow("Next")
        self.assertEqual((result["url"], result["title"]), (base + "/next#item", "Done"))
        self.assertEqual(
            requests, [("GET", path) for path in ("/", "/asset", "/out", "/hop", "/down", "/start", "/next")]
        )
