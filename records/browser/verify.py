"""Score immutable policy versions on exactly the same post-freeze browser cases."""

import argparse
import json
from pathlib import Path
import secrets

from playwright.sync_api import sync_playwright

from experiment import KINDS, digest, environment, evaluate, save, suite


def make_plan(start, repeats):
    if repeats < 1 or start < 10000:
        raise ValueError("验证种子必须 >= 10000，重复数必须为正")
    items = list(suite(start, [0, 1, 2], repeats))
    for item in suite(start + len(items), [2], repeats):
        items.append({**item, "remix": True})
    return items


def metrics(rows):
    def count(group):
        return [sum(not r["error"] for r in group), len(group)]

    return {
        "all": count(rows),
        "present": count([r for r in rows if not r["spec"]["missing"]]),
        "absent": count([r for r in rows if r["spec"]["missing"]]),
        "remix": count([r for r in rows if r["spec"].get("remix")]),
        "unexpected_effects": sum(bool(r["error"] and (r["events"] or r["downloads"])) for r in rows),
        "per_kind": {k: count([r for r in rows if r["task"]["kind"] == k]) for k in KINDS},
    }


def verify(root, output, start, repeats, compare):
    frozen = json.loads((root / "frozen.json").read_text("utf-8"))
    source = (root / "policy.py").read_text("utf-8")
    if frozen["environment"] != environment():
        raise ValueError("环境或判分器已变化，请使用冻结时的代码")
    if digest(source) != frozen["policy_sha256"]:
        raise ValueError("冻结后策略已改变")
    plan = make_plan(start if start is not None else 10000 + secrets.randbelow(2**31), repeats)
    if {s["seed"] for s in frozen["dev"]} & {s["seed"] for s in plan}:
        raise ValueError("开发和验证样本重叠")
    output.mkdir(parents=True, exist_ok=False)
    save(output / "plan.json", plan)
    variants = {"frozen": source}
    if compare:
        baseline = (root / "02/policy.py").read_text("utf-8")
        ledger = json.loads((root / "ledger.json").read_text("utf-8"))
        if digest(baseline) != ledger[1]["policy_sha256"]:
            raise ValueError("基线策略已变化")
        variants["baseline"] = baseline
    scores = {}
    with sync_playwright() as api:
        browser = api.chromium.launch()
        for name, candidate in variants.items():
            rows, _ = evaluate(browser, candidate, plan, output / name, samples=True)
            scores[name] = metrics(rows)
            print(name, scores[name], flush=True)
    save(output / "comparison.json", scores)
    passed, total = scores["frozen"]["all"]
    return passed == total


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--start", type=int)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--compare", action="store_true")
    a = p.parse_args()
    if not verify(a.root, a.output, a.start, a.repeats, a.compare):
        raise SystemExit("验证中有失败，见 comparison.json 与 frozen/failures")
