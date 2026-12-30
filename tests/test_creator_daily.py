"""A full no-network replay and source checks. No personal account or secret is needed."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import call, patch

from examples.creator import daily
from examples.creator.export import export
from examples.creator.task import adapter, studio
from hcu import Unavailable
from hcu.runtime import load_json, save
from hcu.task import Task, create

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "creator"


class PairedDailyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.app = self.home / "app"
        self.live = self.home / "live"
        self.config = {
            "x": dict(source="fxembed", account="sample", id="0000000000000000000"),
            "youtube": dict(source="studio", account="test-channel"),
        }
        self.x = dict(
            account_id=self.config["x"]["id"], username="sample", name="X", followers=0, following=1, posts=2
        )
        self.yt = dict(
            account_id="test-channel", name="Y", followers=3, views_28d=4, watch_hours_28d=0.5, net_28d=-1
        )
        for backend, row in (("json", self.x), ("chrome", self.yt)):
            root = self.home / backend
            sample = self.x["account_id"] if backend == "json" else None
            url = "https://data.example/{id}" if sample else "https://app.example/"
            create(root, backend=backend, url=url, goal="test", sample_id=sample)
            task = Task(root)
            outcome = dict(passed=True, result=[row], errors=[], route=[])
            with patch.object(task, "_visit", return_value=outcome):
                review = task.teach("def act(ui, task): pass", "test")
                self.assertTrue(task.verify([row], review["attempt"])["passed"])
        export(self.home, "json", self.app, youtube="chrome")

    def collect(self, *outcomes):
        config = self.home / "config.json"
        save(config, self.config)
        with (
            patch.object(daily, "APP", self.app),
            patch.object(daily, "run_bundle", side_effect=outcomes) as run,
            patch.object(sys, "argv", ["daily.py", "--config", str(config), "--out", str(self.home)]),
            patch.object(sys, "stdout", None),
        ):
            status = daily.main()
        result = load_json(self.live / "latest.json")
        self.assertEqual(status, 0 if result["status"] == "ok" else 3)
        return result, run.call_args_list

    def test_paired_export_and_same_day_account_switch(self):
        subprocess.run(
            [sys.executable, "-E", "-S", "-B", "-c", "import daily, hcu.inputs, hcu.chrome"],
            cwd=self.app,
            check=True,
        )
        for platform in ("x", "youtube"):
            bundle = self.app / platform
            self.assertEqual({p.name for p in bundle.iterdir()}, {"spec", "policy.py", "manifest.json"})
            self.assertEqual(list((bundle / "spec").iterdir()), [bundle / "spec/task.json"])
        files = b"".join(p.read_bytes() for p in self.app.rglob("*") if p.is_file())
        for value in (self.x["account_id"], self.yt["account_id"]):
            self.assertNotIn(value.encode(), files)
        x, yt = dict(passed=True, result=[self.x]), dict(passed=True, result=[self.yt])
        first, calls = self.collect(x, yt)
        self.assertEqual(first["status"], "ok")
        self.assertEqual(
            calls,
            [call(self.app / "x", None, {"id": self.x["account_id"]}), call(self.app / "youtube", None, {})],
        )
        accounts = load_json(self.live / "report.json")["accounts"]
        self.assertEqual((accounts["x"]["source"], accounts["x"]["followers"]), ("fxembed", 0))
        self.assertEqual((accounts["youtube"]["source"], accounts["youtube"]["net_28d"]), ("studio", -1))
        self.config["youtube"]["account"] = "other"
        partial, _ = self.collect(x, yt)
        self.assertEqual(partial["status"], "partial")
        self.assertNotIn("youtube", load_json(self.live / "report.json")["accounts"])
        with closing(sqlite3.connect(self.live / "history.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM snapshots").fetchone()[0], 2)

    def test_failed_revision_is_relearnable_without_raw_data(self):
        failed = dict(passed=False, errors=["sensitive"], view="sensitive", route=["sensitive"])
        result, _ = self.collect(failed, Unavailable("sensitive"))
        self.assertEqual(result["status"], "unavailable")
        self.assertNotIn("sensitive", str(result))
        failure = self.live / f"failure-{result['date']}-x.json"
        self.assertNotIn("sensitive", failure.read_text("utf-8"))
        self.assertNotIn(self.x["account_id"], failure.read_text("utf-8"))
        self.assertEqual(Task(self.home / "json").relearn(failure=failure)["state"], "LEARNING")
        incomplete = self.home / "incomplete"
        with self.assertRaises(ValueError):
            export(self.home, "json", incomplete, youtube="chrome")
        self.assertFalse(incomplete.exists())

    def test_invalid_account_and_metrics_are_never_written(self):
        for x, yt in (
            (dict(username="other"), dict(net_28d=False)),
            (dict(followers=True), dict(views_28d=-1)),
            (dict(posts=2**63), dict(watch_hours_28d=float("nan"))),
            (dict(following=-1), dict(extra=0)),
        ):
            with self.subTest(x=x, yt=yt):
                result, _ = self.collect(
                    dict(passed=True, result=[dict(self.x, **x)]),
                    dict(passed=True, result=[dict(self.yt, **yt)]),
                )
                self.assertEqual(result["status"], "unavailable")
        self.config["x"]["id"] = 1
        partial, calls = self.collect(dict(passed=True, result=[self.yt]))
        self.assertEqual(partial["status"], "partial")
        self.assertEqual(calls, [call(self.app / "youtube", None, {})])
        with closing(sqlite3.connect(self.live / "history.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT platform FROM snapshots").fetchall(), [("youtube",)])


class CreatorDailyTests(unittest.TestCase):
    def test_external_provider_receives_only_public_id(self):
        profile = {
            "screen_name": "demo",
            "name": "Blue",
            "id": "123",
            "statuses": 5,
            "followers": 7,
            "following": 3,
            "unused": "sensitive",
        }
        params = dict(account="@demo", platform="x", id="123", source="fxembed")
        with (
            patch.dict(os.environ, {"X_BEARER_TOKEN": "sensitive"}),
            patch.object(adapter, "_fetch", return_value={"code": 200, "user": profile}) as fetch,
        ):
            view, check = adapter.prepare_data("live", params)
            self.assertEqual(check["followers"], 7)
            self.assertEqual(fetch.call_args.args[1], "https://api.fxtwitter.com/2/profile/id:123")
            self.assertNotIn("sensitive", str(fetch.call_args) + str(view))
            for changed in (dict(account="other"), dict(id="124")):
                with self.assertRaises(Unavailable):
                    adapter.prepare_data("live", {**params, **changed})

    def test_studio_rejects_a_different_channel(self):
        response = json.dumps(
            {"section": "Current subscribers\n3", "path": "/channel/other", "title": "Demo"}
        )
        with (
            patch.object(studio, "_command", return_value=["opencli"]),
            patch.object(
                studio.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, response.encode())
            ) as call,
        ):
            with self.assertRaises(Unavailable):
                studio.studio("UC" + "0" * 22)
            self.assertEqual(call.call_args.args[0][-1], "close")

    def test_frozen_export_from_scratch_without_site_packages(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            root = home / "creator"
            create(root, EXAMPLE / "task")
            task = Task(root)
            first = (EXAMPLE / "policies" / "v1.py").read_text("utf-8")
            second = (EXAMPLE / "policies" / "v2.py").read_text("utf-8")
            self.assertTrue(task.teach(first, "initial")["promoted"])
            self.assertEqual(task.run("yt-studio-flat", {})["state"], "NEEDS_RELEARNING")
            task.relearn("yt-studio-unknown", "yt-studio-flat-en")
            self.assertTrue(task.teach(second, "new-session")["promoted"])
            self.assertIsNone(task.run("yt-studio-unknown", {})["result"]["net_28d"])
            self.assertEqual(task.run("yt-studio-flat", {})["result"]["net_28d"], 0)
            app = home / "installed"
            export(home, "creator", app)
            subprocess.run(
                [sys.executable, "-E", "-S", "-B", app / "daily.py", "--demo", "--out", home],
                cwd=home,
                check=True,
                capture_output=True,
                timeout=45,
            )
            report = load_json(home / "demo/report.json")
            self.assertTrue(report["demo"])
            self.assertEqual(report["accounts"]["x"]["delta_1d"], -7)
            self.assertEqual(report["accounts"]["youtube"]["delta_1d"], -10)
            self.assertEqual(report["accounts"]["youtube"]["daily"][0]["net"], -8)
            with closing(sqlite3.connect(report["database"])) as db:
                self.assertEqual(db.execute("select count(*) from snapshots").fetchone()[0], 6)
            self.assertFalse((home / "live").exists())
