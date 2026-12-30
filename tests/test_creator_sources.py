"""Exercise API contracts without live accounts or credentials."""

import io
import json
import os
import unittest
from datetime import date
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from examples.creator.task import adapter
from hcu import Unavailable, inputs


def response(data):
    return io.BytesIO(json.dumps(data).encode("utf-8"))


class LearnedInputs(unittest.TestCase):
    def test_hidden_tab_timeout_is_not_evidence_for_relearning(self):
        spec = {"backend": "chrome", "url": "https://app.example/"}
        policy = "STEPS = [{'menu':'#account'}, {'read':{'count':['.metric','text']}}]"
        with (
            patch("hcu.chrome._command", return_value=["opencli"]),
            patch("hcu.chrome.sleep"),
            patch("hcu.chrome.subprocess.run") as run,
        ):
            run.return_value.returncode = 0
            run.return_value.stdout = b'{"pending":null,"hidden":true}'
            with self.assertRaises(Unavailable):
                inputs.collect(spec, policy, {})
            run.return_value.stdout = b'{"pending":null,"hidden":false}'
            self.assertFalse(inputs.collect(spec, policy, {})["passed"])

    def test_status_contains_no_private_fields_on_failure(self):
        with patch("hcu.chrome.capture", return_value={"private": "private-value", "views": "18"}):
            for strategy in [
                "def act(ui,task): return [{'value':19, 'label':ui.view()['data']['private']}]",
                "def act(ui,task): raise ValueError(ui.view()['data']['private'])",
                "def act(ui,task): return [{'value':18}]",
            ]:
                result = inputs.collect({"backend": "chrome", "url": "https://app.example/"}, strategy, {})
                self.assertFalse(result["passed"])
                self.assertNotIn("private-value", json.dumps(result))

    def test_only_the_observed_number_is_forwarded(self):
        with patch.object(inputs, "build_opener") as opener:
            get = opener.return_value.open
            get.return_value = response({"data": {"count": 42, "bio": "private-value"}})
            query = "https://api.example/user/{id}"
            fields = "FIELDS={'followers':'data.count'}"
            self.assertEqual(inputs.public_fields(query, "345", fields), {"followers": 42})
            call = get.call_args.args[0]
            self.assertEqual(call.full_url, "https://api.example/user/345")
            self.assertNotIn("Cookie", call.headers)
            self.assertNotIn("Authorization", call.headers)
            self.assertIsNone(opener.call_args.args[0]().redirect_request())
            with self.assertRaises(ValueError):
                inputs.public_fields(query, "345?extra=bad", fields)
            get.assert_called_once()


class CreatorSources(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        opener = patch.object(adapter, "build_opener")
        self.http = opener.start().return_value.open
        self.addCleanup(opener.stop)

    def test_network_failures_do_not_disclose_tokens_or_substitute_data(self):
        x = {"platform": "x", "account": "InkDemo"}
        yt = {"platform": "youtube", "account": "@Studio"}
        for request in (x, yt):
            with self.assertRaises(Unavailable):
                adapter.prepare_data("live", request)
        self.http.assert_not_called()
        os.environ["X_BEARER_TOKEN"] = "secret-test-value"
        for issue in (
            HTTPError("https://api.x.com/secret-test-value", 429, "secret-test-value", {}, None),
            OSError("secret-test-value"),
            response({"data": {"id": "secret-test-value"}}),
            response({"errors": [{"message": "secret-test-value"}]}),
        ):
            self.http.side_effect = [issue]
            with self.assertRaises(Unavailable) as error:
                adapter.prepare_data("live", x)
            self.assertNotIn("secret-test-value", str(error.exception))

    def test_x_bearer_and_legacy_counters(self):
        os.environ["X_BEARER_TOKEN"] = "secret-test-value"
        user = dict(adapter.FIXTURES["x-legacy"]["user"]["data"], private="secret-test-value")
        self.http.return_value = response({"data": user})
        payload, expected = adapter.prepare_data("live", {"platform": "x", "account": "@MoonDemo"})
        request = self.http.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer secret-test-value")
        self.assertNotIn("secret-test-value", request.full_url + json.dumps([payload, expected]))
        self.assertEqual(urlsplit(request.full_url).path, "/2/users/by/username/MoonDemo")
        self.assertEqual((expected["posts"], expected["followers"]), (0, 0))
        self.assertTrue(adapter.evaluate("live", {}, {**expected, "followers": False}, expected))

    def test_public_youtube_hidden_count_and_missing_metrics(self):
        os.environ["YOUTUBE_API_KEY"] = "secret-test-value"
        self.http.return_value = response(adapter.FIXTURES["yt-hidden"]["channel"])
        payload, expected = adapter.prepare_data("live", {"platform": "youtube", "account": "@Studio"})
        self.http.assert_called_once()
        request = self.http.call_args.args[0]
        self.assertEqual(parse_qs(urlsplit(request.full_url).query)["forHandle"], ["@Studio"])
        self.assertEqual(request.get_header("X-goog-api-key"), "secret-test-value")
        self.assertNotIn("secret-test-value", request.full_url + json.dumps([payload, expected]))
        self.assertEqual((expected["followers"], expected["views"], expected["daily"]), (None, None, []))
        self.assertTrue(adapter.evaluate("live", {}, {**expected, "followers": 0}, expected))

    def test_channel_id_and_oauth_reports_respect_analytics_columns_and_dates(self):
        for key in ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN"):
            os.environ["YOUTUBE_" + key] = "secret-test-value"
        sample = adapter.FIXTURES["yt-shuffled"]
        channel = sample["channel"]["items"][0]["id"]
        self.http.side_effect = [
            response({"access_token": "secret-access"}),
            response(sample["channel"]),
            response(sample["analytics"]),
        ]
        payload, expected = adapter.prepare_data("live", {"platform": "youtube", "account": channel})
        refresh, lookup, report = [call.args[0] for call in self.http.call_args_list]
        self.assertEqual(refresh.get_method(), "POST")
        self.assertEqual(parse_qs(refresh.data.decode())["grant_type"], ["refresh_token"])
        self.assertNotIn("secret", json.dumps([payload, expected]) + lookup.full_url + report.full_url)
        self.assertEqual(report.get_header("Authorization"), "Bearer secret-access")
        query = parse_qs(urlsplit(report.full_url).query)
        self.assertEqual(query["ids"], ["channel==" + channel])
        self.assertEqual(query["dimensions"], ["day"])
        start, end = [date.fromisoformat(query[k][0]) for k in ("startDate", "endDate")]
        self.assertEqual((end - start).days, 13)
        self.assertEqual(
            expected["daily"],
            [
                {"date": "2026-11-08", "gained": 2, "lost": 0, "views": 98, "watch_minutes": 45},
                {"date": "2026-11-09", "gained": 0, "lost": 1, "views": 83, "watch_minutes": 40},
            ],
        )
        reversed_rows = {**expected, "daily": expected["daily"][::-1]}
        self.assertTrue(adapter.evaluate("live", {}, reversed_rows, expected))
        self.assertFalse(adapter.evaluate("live", {}, json.loads(json.dumps(expected)), expected))
