"""Protocol shared by learning and offline evaluation. The grader never sees model output as code."""

import hashlib
import json
from pathlib import Path

from browser import ROOT, trial


def environment():
    names = ("browser.py", "policy_worker.py", "cases.py", "workbench.html", "experiment.py", "verify.py")
    return {name: digest((ROOT / name).read_text("utf-8")) for name in names}


KINDS = ("tap", "lookup", "export", "ticket")


def suite(start, levels, count):
    for _ in range(count):
        for level in levels:
            for kind in KINDS:
                for missing in (False, True):
                    yield dict(seed=start, kind=kind, level=level, missing=missing)
                    start += 1


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def save(path: Path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", "utf-8")


def summary(rows):
    return {k: sum(not r["error"] for r in rows if r["spec"]["kind"] == k) for k in KINDS}


def evaluate(browser, source, specs, folder, samples=False):
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    feedback = []
    seen = set()
    with (folder / "trials.jsonl").open("w", encoding="utf-8") as log:
        for spec in specs:
            label = spec["kind"]
            capture = (
                folder / f"{label}.png" if samples and not spec["missing"] and label not in seen else None
            )
            result, trace = trial(browser, source, spec, capture)
            if capture:
                seen.add(label)
            result["error"] = (result["error"] or "").replace(str(ROOT), ".") or None
            result["moves"] = [[t["op"], *t["args"]] for t in trace]
            last = result.pop("last_view", None)
            rows.append(result)
            log.write(json.dumps(result, ensure_ascii=False) + "\n")
            log.flush()
            if result["error"]:
                failed = folder / "failures"
                failed.mkdir(exist_ok=True)
                save(failed / f"{spec['seed']}.json", dict(**result, trace=trace, last_view=last))
                if not samples:
                    feedback.append(
                        dict(
                            task=result["task"],
                            error=result["error"],
                            actions=result["moves"][-10:],
                            answer=result["answer"],
                            last_view=last,
                        )
                    )
    score = sum(not r["error"] for r in rows)
    report = dict(
        policy_sha256=digest(source),
        chromium=browser.version,
        passed=score,
        total=len(rows),
        passed_by_kind=summary(rows),
        missing_passed=sum(r["spec"]["missing"] and not r["error"] for r in rows),
        actions=sum(r["actions"] for r in rows),
    )
    save(folder / "score.json", report)
    print(f"{folder}: {score}/{len(rows)} {summary(rows)}", flush=True)
    return rows, feedback


def select_feedback(failures):
    # Show one observation per distinct situation, prioritising different task types.
    chosen = {}
    for f in failures:
        view = f.get("last_view") or {}
        key = (f["task"]["kind"], f["error"].splitlines()[-1], view.get("text", "")[:7])
        chosen.setdefault(key, f)
    return list(chosen.values())[:9]
