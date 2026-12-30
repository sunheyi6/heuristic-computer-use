import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from examples.creator.report import record_day


def snapshot(followers, account="100", platform="x", **extra):
    return dict(platform=platform, account_id=account, name="账号", followers=followers, **extra)


class ReportsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def record(self, day, results, errors=None, demo=False):
        return record_day(self.root, f"2026-12-{day:02}", results, errors or {}, demo=demo)

    def test_calendar_days_gaps_identity_and_rerun(self):
        self.record(1, [snapshot(11, posts=4)])
        gap = self.record(7, [snapshot(9, posts=5)])
        self.assertIsNone(gap["accounts"]["x"]["delta_1d"])
        self.record(7, [snapshot(8, posts=6)])
        change = self.record(8, [snapshot(13, posts=6)])
        row = change["accounts"]["x"]
        self.assertEqual((row["delta_1d"], row["delta_7d"], row["posts_delta_1d"]), (5, 2, 0))
        switched = self.record(8, [snapshot(0, "another")])
        self.assertIsNone(switched["accounts"]["x"]["delta_1d"])
        self.assertNotIn("x", self.record(8, [], {"x": "网络异常"})["accounts"])
        original = self.record(9, [snapshot(12)])
        self.assertEqual(original["accounts"]["x"]["delta_1d"], -1)
        with closing(sqlite3.connect(original["database"])) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM snapshots").fetchone()[0], 5)

    def test_failure_and_demo_separation(self):
        live = self.record(7, [snapshot(100)])
        demo = self.record(8, [snapshot(0)], demo=True)
        self.assertNotEqual(demo["database"], live["database"])
        self.assertIsNone(demo["accounts"]["x"]["delta_1d"])
        self.assertIn("模拟数据", Path(demo["html"]).read_text("utf-8"))
        self.record(8, [snapshot(15)])
        unavailable = self.record(8, [], {"x": "没有权限"})
        self.assertTrue(unavailable["accounts"]["x"]["stale"])
        self.assertEqual(unavailable["status"], "unavailable")
        self.assertEqual(unavailable["accounts"]["x"]["followers"], 15)
        recovered = self.record(9, [snapshot(0)], {"youtube": "拒绝访问"})
        self.assertEqual(recovered["accounts"]["x"]["delta_1d"], -15)
        self.assertEqual(recovered["status"], "partial")
        self.assertNotIn("youtube", recovered["accounts"])

    def test_analytics_revisions_nulls_and_safe_output(self):
        metrics = dict(date="2026-12-21", gained=10, lost=12, views=500, watch_minutes=150)
        self.record(22, [snapshot(None, platform="youtube", daily=[metrics])])
        channel = snapshot(1100, platform="youtube", daily=[dict(metrics, lost=10)])
        channel["name"] = "a|b<script>test()</script><img src=x>"
        result = self.record(23, [channel], {"x": "<script>alert(1)</script>"})
        row = result["accounts"]["youtube"]
        self.assertTrue(row["approximate"])
        self.assertIsNone(row["delta_1d"])
        self.assertEqual([item["net"] for item in row["daily"]], [0])
        self.assertEqual(json.loads(Path(result["json"]).read_text("utf8")), result)
        for fmt in ["markdown", "html"]:
            report = Path(result[fmt]).read_text("utf8")
            self.assertNotIn("<script>", report)
            self.assertNotIn("<img", report)
            self.assertIn("2026-12-21", report)

    def test_studio_is_neither_public_estimate_nor_daily_analytics(self):
        self.record(27, [snapshot(1080, platform="youtube")])
        studio = snapshot(
            1093, platform="youtube", source="studio", views_28d=8200, watch_hours_28d=10.5, net_28d=-3
        )
        result = self.record(28, [studio])
        channel = result["accounts"]["youtube"]
        self.assertFalse(channel["approximate"])
        for field in ("delta_1d", "views", "posts", "following"):
            self.assertIsNone(channel[field])
        self.assertEqual(channel["daily"], [])
        for fmt in ("markdown", "html"):
            report = Path(result[fmt]).read_text("utf8")
            self.assertIn("28 天", report)
            self.assertIn("10.5", report)
            self.assertIn("-3", report)
        newer = self.record(29, [dict(studio, followers=1101)])
        self.assertEqual(newer["accounts"]["youtube"]["delta_1d"], 8)
        self.assertIsNone(newer["accounts"]["youtube"]["views_delta_1d"])
