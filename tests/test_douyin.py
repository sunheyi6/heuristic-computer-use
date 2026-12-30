"""Offline checks for independent grading and the replay provenance."""

import io
import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from examples.douyin import adapter
from hcu import Unavailable
from hcu.browser import observe


class DouyinTests(unittest.TestCase):
    def test_each_layout_uses_two_periods_and_keeps_numeric_reference_out_of_page(self):
        periods = {}
        with sync_playwright() as api:
            browser = api.chromium.launch()
            page = browser.new_page()
            page.context.set_offline(True)
            for case in adapter.FIXTURES:
                with self.subTest(case=case):
                    reference = adapter.prepare(page, case, {"limit": 20})
                    page_text = observe(page)["text"]
                    periods[case] = reference["updated_at"]
                    self.assertEqual(len(reference["rows"]), 20)
                    for row in reference["rows"]:
                        self.assertIn(row["title"], page_text)
                        self.assertIn(adapter._label(row["heat"]), page_text)
                        self.assertNotIn(str(row["heat"]), page_text)
            self.assertNotEqual(periods["snapshot"], periods["snapshot-holdout"])
            self.assertNotEqual(periods["redesign"], periods["redesign-holdout"])
            self.assertNotEqual(periods["snapshot-holdout"], periods["redesign-holdout"])

    def test_strict_rows_and_no_answer_key_in_errors(self):
        stamp = "2026-12-30 21:14:23"
        first = {"rank": 1, "title": "话题甲", "heat": "1117.6万+"}
        second = {"rank": 2, "title": "话题乙", "heat": "900万+"}
        reference = {
            "updated_at": stamp,
            "rows": [dict(first, heat=11_176_597), dict(second, heat=9_000_835)],
        }

        def grade(rows):
            result = {"updated_at": stamp, "rows": rows}
            return adapter.evaluate("snapshot", {"limit": 2}, result, reference)

        self.assertFalse(grade([first, second]))
        for rows in (
            [second, first],
            [first],
            [dict(first, rank=True), second],
            [dict(first, title="话题丙"), second],
            [dict(first, heat="1117.7万+"), second],
            [dict(first, extra=0), second],
        ):
            errors = grade(rows)
            self.assertTrue(errors)
            self.assertNotIn("话题甲", str(errors))
            self.assertNotIn("1117.6", str(errors))

    def test_live_publication_race_and_connection_retry(self):
        now = datetime.now(adapter.BEIJING)
        stamp = now.strftime("%Y-%m-%d %H:%M:%S")
        old = (now - timedelta(minutes=3)).strftime("%Y-%m-%d %H:%M:%S")
        answer = {"updated_at": stamp, "rows": [{"rank": 1, "title": "话题", "heat": "900万+"}]}

        def response(period):
            data = {
                "active_time": period,
                "status_code": 0,
                "word_list": [{"word": "话题", "hot_value": 9_000_100}],
            }
            return io.BytesIO(json.dumps(data).encode())

        with patch.object(adapter, "sleep"), patch.object(adapter, "urlopen") as feed:
            feed.side_effect = [TimeoutError(), response(old), response(stamp)]
            self.assertFalse(adapter.evaluate("live", {"limit": 1}, answer, None))
            feed.side_effect = [response(old) for _ in range(3)]
            with self.assertRaises(Unavailable):
                adapter.evaluate("live", {"limit": 1}, answer, None)
