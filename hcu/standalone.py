"""Entry point copied to run.py in an exported task."""

import argparse
import json
import sys
from pathlib import Path

from hcu import Unavailable
from hcu.runtime import run_bundle, save


def options(parser):
    parser.add_argument("--case", help="Use an alternate environment declared by the adapter")
    parser.add_argument("--params", type=json.loads, default={}, help="JSON overrides of known parameters")
    parser.add_argument("--output", type=Path, help="Write the verified result as JSON")


def check_destination(path, root):
    if path is None:
        return
    target = path.resolve()
    if target.is_relative_to(root.resolve()):
        relative = target.relative_to(root.resolve())
        if (
            not relative.parts
            or relative.parts[0] in {"spec", "hcu", "attempts"}
            or target.suffix != ".json"
            or target.name in {"state.json", "manifest.json"}
            or target.name.startswith("failure-v")
        ):
            raise ValueError("Choose a JSON output outside the task's internal files")
    if target.is_dir():
        raise ValueError("Expected an output file")
    path.parent.mkdir(parents=True, exist_ok=True)


def emit(value, output=None):
    if output is not None and value.get("passed"):
        save(output, value["result"])
    print(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))
    return 2 if value.get("passed") is False or value.get("promoted") is False else 0


def failure(exc):
    temporary = isinstance(exc, Unavailable)
    emit({"error": str(exc), "state": "UNAVAILABLE" if temporary else "ERROR"})
    return 3 if temporary else 1


def main():
    parser = argparse.ArgumentParser(description="Run a frozen browser task")
    options(parser)
    parser.add_argument("--failure-log", type=Path, help="Save a failure for hcu relearn --failure")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    try:
        check_destination(args.output, root)
        check_destination(args.failure_log, root)
        if args.output and args.failure_log and args.output.resolve() == args.failure_log.resolve():
            raise ValueError("Choose separate output and failure files")
        if not isinstance(args.params, dict):
            raise ValueError("--params must be a JSON object")
        result = run_bundle(root, args.case, args.params)
        if not result["passed"] and args.failure_log:
            save(args.failure_log, result)
        return emit(result, args.output)
    except (OSError, ValueError, KeyError, Unavailable) as exc:
        return failure(exc)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
