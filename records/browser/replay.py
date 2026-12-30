"""Rerun one recorded task in Chromium without the learning backend."""

import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from browser import trial
from experiment import digest, environment


def replay(root, stage, seed, headless):
    manifest = json.loads((root / "frozen.json").read_text("utf-8"))
    if manifest["environment"] != environment():
        raise ValueError("运行环境与冻结版本不符")
    plan = json.loads((root / "holdout/plan.json").read_text("utf-8")) + manifest["dev"]
    if seed is None:
        spec = next(s for s in plan if s.get("remix") and s["kind"] == "ticket" and not s["missing"])
    else:
        spec = next((s for s in plan if s["seed"] == seed), None)
        if not spec:
            raise ValueError("该种子不在记录中")
    if stage == "frozen":
        folder, expected = root, manifest
    else:
        folder = root / stage
        expected = json.loads((folder / "score.json").read_text("utf-8"))
    source = (folder / "policy.py").read_text("utf-8")
    if digest(source) != expected["policy_sha256"]:
        raise ValueError("策略与记录不符")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, slow_mo=0 if headless else 155)
        result, trace = trial(browser, source, spec)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("动作顺序", " → ".join(t["op"] for t in trace))
    if result["error"]:
        raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parent / "evidence")
    p.add_argument("--seed", type=int)
    p.add_argument("--stage", default="frozen", help="frozen、compact 或轮次目录名，例如 02")
    p.add_argument("--headless", action="store_true")
    a = p.parse_args()
    replay(a.root, a.stage, a.seed, a.headless)
