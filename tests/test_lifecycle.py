"""Exercise the CLI and standalone runner without a model or external network."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from hcu import Unavailable
from hcu.runtime import load_json, save
from hcu.task import Task, create

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "douyin"
SESSIONS = ROOT / "examples" / "sessions"


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / "demo"

    def cli(self, *args, code=0):
        return self.invoke(["-m", "hcu", "--home", self.home, *args], ROOT, code)

    def invoke(self, args, cwd, code):
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "PATH",
                "USERPROFILE",
                "APPDATA",
                "LOCALAPPDATA",
                "SYSTEMROOT",
                "HOME",
                "TEMP",
                "TMP",
                "PLAYWRIGHT_BROWSERS_PATH",
                "WINDIR",
            }
        }
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", *args],
            cwd=cwd,
            env=env,
            capture_output=True,
            timeout=60,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, code, (proc.stderr, proc.stdout))
        return json.loads(proc.stdout)

    def test_two_teachers_and_standalone_handoff(self):
        self.cli("init", "demo", "--from", SAMPLE)
        first = self.cli("teach", "demo", SESSIONS / "v1.py", "--teacher", "one")
        self.assertTrue(first["promoted"])
        self.assertEqual(first["holdout_passed"], 1)
        self.cli("observe", "demo", "--case", "snapshot-holdout", code=1)
        self.cli("export", "demo", self.root / "spec" / "nested", code=1)
        self.cli("run", "demo", "--output", self.root / "state.json", code=1)
        bundle = self.home / "app"
        self.cli("export", "demo", bundle)
        self.assertFalse((bundle / "hcu" / "task.py").exists())
        log = self.home / "failure.json"
        output = self.home / "output.json"
        save(output, {"previous": True})
        result = self.invoke(
            ["run.py", "--case", "redesign", "--failure-log", log, "--output", output], bundle, 2
        )
        self.assertEqual(result["state"], "NEEDS_RELEARNING")
        self.assertEqual(load_json(output), {"previous": True})
        self.assertEqual(self.cli("status", "demo")["state"], "READY")
        self.cli("relearn", "demo", "--failure", log, "--holdout", "typo", code=1)
        info = self.cli("relearn", "demo", "--failure", log, "--holdout", "redesign-holdout")
        self.assertEqual(info["state"], "LEARNING")
        self.assertEqual(info["active"]["teacher"], "one")
        self.assertEqual(info["train"][-1]["case"], "redesign")
        self.cli("run", "demo", code=1)
        repaired = self.cli("teach", "demo", SESSIONS / "v2.py", "--teacher", "two")
        self.assertEqual((repaired["passed"], repaired["holdout_passed"], repaired["version"]), (2, 2, 2))
        self.assertEqual(repaired["regressed"], [])
        self.cli("relearn", "demo", "--failure", log, code=1)
        self.cli("export", "demo", self.home / "updated")
        result = self.invoke(
            ["run.py", "--case", "redesign", "--params", '{"limit":5}'], self.home / "updated", 0
        )
        self.assertEqual(len(result["result"]["rows"]), 5)

    def test_holdout_regression_and_failed_live_write(self):
        # Tiny second task. The page and grader are supplied outside the core.
        template = self.home / "source"
        template.mkdir()
        save(
            template / "task.json",
            {
                "goal": "Identify the rendered label",
                "train": ["a", "b"],
                "holdout": ["c"],
                "live": "current",
                "params": {},
                "actions": ["view", "click"],
            },
        )
        (template / "adapter.py").write_text(
            """FIXTURES = ['changed']
def prepare(page, case, params):
    label = 'new' if case in ('current','changed') else case
    page.set_content('<main>' + label + '</main>')
    return label
def evaluate(case, params, answer, context):
    return [] if answer == context else ['wrong']
""",
            "utf-8",
        )
        create(self.root, template)
        task = Task(self.root)
        partial = "def act(ui, task): return 'a'"
        original = "def act(ui, task): return ui.view()['text'][:1]"
        self.assertFalse(task.teach(partial, "start")["promoted"])
        failed = task.teach("def act(ui, task): return 'b'", "regression")
        self.assertEqual(failed["regressed"], [0])
        self.assertEqual(task.data["best"]["teacher"], "start")
        failed = task.teach("def act(ui, task): return ui.view()['text'].replace('c', '')", "overfit")
        self.assertFalse(failed["promoted"])
        self.assertIsNone(task.data["active"])
        report = load_json(self.root / failed["feedback"])
        self.assertEqual(set(report["holdout"][0]), {"case", "passed"})
        self.assertTrue(task.teach(original, "winner")["promoted"])
        with patch("hcu.task.execute", side_effect=Unavailable("outage")), self.assertRaises(Unavailable):
            task.run(None, {})
        self.assertEqual(Task(self.root).data["state"], "READY")
        self.assertEqual(task.run(None, {})["state"], "NEEDS_RELEARNING")
        with self.assertRaises(ValueError):
            task.relearn()
        task.relearn("changed")
        self.assertNotIn("current", [r["case"] for r in task.data["train"]])
        self.assertEqual(task.data["active"]["teacher"], "winner")
        (self.root / task.data["active"]["file"]).write_text("def act(ui, task): return None", "utf-8")
        with self.assertRaises(ValueError):
            Task(self.root).status()

    def test_spec_is_pinned_and_concurrent_changes_are_rejected(self):
        create(self.root, SAMPLE)
        other = Task(self.root)
        with Task(self.root).exclusive():
            with self.assertRaises(ValueError), other.exclusive():
                self.fail("Concurrent writer entered")
        with other.exclusive():
            pass
        (self.root / "spec" / "adapter.py").write_text("pass", "utf-8")
        with self.assertRaises(ValueError):
            Task(self.root)

    def test_public_url_review_export_and_relearning(self):
        pages = {"/": '<a href="/next">Next</a>', "/next": '<a href="/a">Aster</a>'}

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if self.path in pages else 404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(pages.get(self.path, "").encode())

            def log_message(self, *args):
                pass

        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Site))
        thread = Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/"
        info = self.cli("init", "demo", "--url", url, "--goal", "Collect item links on the last page")
        self.assertEqual(info["state"], "LEARNING")
        view = self.cli("explore", "demo", "--follow", "Next")["view"]
        self.assertEqual(view["url"], url + "next")
        self.assertEqual(view["controls"][0]["name"], "Aster")
        self.assertEqual(view["controls"][0]["href"], url + "a")

        policy = self.home / "policy.py"
        policy.write_text(
            """def act(ui, task):
    ui.follow(next(c["ref"] for c in ui.view()["controls"] if c["name"] == "Next"))
    return [{"name": c["name"], "url": c["href"]} for c in ui.view()["controls"]]
""",
            "utf-8",
        )
        review = self.cli("teach", "demo", policy)
        self.assertEqual((review["state"], review["attempt"]), ("REVIEW", 1))
        bundle = self.home / "app"
        self.cli("export", "demo", bundle, code=1)

        # A cached teaching result would match the old reference and pass incorrectly.
        expected = self.home / "expected.json"
        save(expected, [{"name": "Aster", "url": url + "a"}])
        pages["/next"] = '<a href="/b">Birch</a>'
        failed = self.cli("verify", "demo", expected, "--attempt", "1", code=2)
        self.assertEqual(failed["state"], "LEARNING")
        self.assertEqual(self.cli("teach", "demo", policy)["attempt"], 2)
        save(expected, [{"name": "Birch", "url": url + "b"}])
        self.cli("verify", "demo", expected, "--attempt", "1", code=1)
        ready = self.cli("verify", "demo", expected, "--attempt", "2")
        self.assertEqual(ready["state"], "READY")
        self.cli("export", "demo", bundle)

        pages["/next"] = '<a href="/c">Cedar</a>'
        result = self.invoke(["run.py"], bundle, 0)
        self.assertEqual(result["result"], [{"name": "Cedar", "url": url + "c"}])
        pages["/"] = pages["/next"]
        log = self.home / "failure.json"
        self.invoke(["run.py", "--failure-log", log], bundle, 2)
        self.assertEqual(self.cli("relearn", "demo", "--failure", log)["state"], "LEARNING")
        policy.write_text(
            'def act(ui, task):\n    return [{"name": "Aster", "url": ui.view()["controls"][0]["href"]}]',
            "utf-8",
        )
        self.assertEqual(self.cli("teach", "demo", policy, code=2)["state"], "LEARNING")
        policy.write_text(
            'def act(ui, task):\n    link = ui.view()["controls"][0]\n'
            '    return [{"name": link["name"], "url": link["href"]}]',
            "utf-8",
        )
        self.assertEqual(self.cli("teach", "demo", policy)["state"], "REVIEW")
