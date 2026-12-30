"""Offline, post-learning exercise of the submitted policies and the shared daily ledger."""

import argparse
from pathlib import Path
from unittest.mock import patch

from examples.creator.daily import collect, requests
from hcu.runtime import load_json

HERE = Path(__file__).resolve().parent
CHANNEL = "UC" + "a" * 22
CONFIG = {
    "x": {"source": "fxembed", "account": "example", "id": "99999"},
    "youtube": {"source": "studio", "account": CHANNEL},
}


def sample(fans, subs, net):
    # Feed only the observed values. No HTTP, accounts, browser session or real IDs.
    public = dict(
        code=200,
        account_id="99999",
        username="example",
        name="演示专栏",
        followers=fans,
        following=15,
        posts=90,
    )
    card = dict(
        path="/channel/" + CHANNEL,
        owner="我的频道",
        name="演示频道",
        current_label="当前订阅人数",
        current=f"{subs:,}",
        period="过去 28 天",
        trend=f"{net} 过去 28 天内",
        views_label="观看次数",
        views="3,140",
        hours_label="观看时长（小时）",
        hours="15.3",
    )
    return public, card


def replay(app, out):
    inputs = requests(CONFIG, paired=True)
    results = []
    for day, fans, subs, net in [(1, 1000, 1300, 0), (2, 1032, 1310, 10), (3, 1028, 1308, -2)]:
        public, card = sample(fans, subs, net)
        with (
            patch("hcu.inputs.public_fields", return_value=public),
            patch("hcu.chrome.capture", return_value=card),
        ):
            summary = collect(app, out / "demo", f"2026-12-0{day}", inputs, demo=True, paired=True)
        if summary["status"] != "ok":
            raise RuntimeError(summary["errors"])
        rows = load_json(out / "demo/report.json")["accounts"]
        if rows["youtube"]["net_28d"] != net:
            raise ValueError("28-day value mismatch")
        results.append(tuple(rows[name]["delta_1d"] for name in ("x", "youtube")))
    if results != [(None, None), (32, 10), (-4, -2)]:
        raise ValueError(results)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="A verified paired export")
    parser.add_argument("out", type=Path, help="Writes only into the demo/ subdirectory")
    args = parser.parse_args()
    for platform, source in (("x", "x_public.py"), ("youtube", "youtube_chrome.py")):
        if (args.app / platform / "policy.py").read_text("utf8") != (HERE / source).read_text("utf8"):
            raise ValueError("This replay targets the recorded policies")
    print(replay(args.app, args.out))
