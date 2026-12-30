"""Collect one verified snapshot per platform from a template or paired learned tasks."""

import argparse
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path

from hcu import Unavailable
from hcu.runtime import load_json, run_bundle, save

if __package__:
    from .report import record_day
else:
    from report import record_day

APP = Path(__file__).resolve().parent
PLATFORMS = ("x", "youtube")


def requests(config, *, paired=False):
    # Keep the configuration local. Credentials belong to the trusted adapter only.
    if not isinstance(config, dict) or set(config) != set(PLATFORMS):
        raise ValueError("配置须包含 x 和 youtube 两个账号")
    if paired:
        # Validate each account independently so an invalid entry cannot block its peer.
        return {platform: (None, entry) for platform, entry in config.items()}
    result = {}
    for platform, entry in config.items():
        if not isinstance(entry, dict) or set(entry) - {"source", "account", "id"}:
            raise ValueError("配置仅支持账号、来源和公开数字 ID")
        if not all(type(v) is str for v in entry.values()) or not entry.get("account", "").strip():
            raise ValueError("账号信息不完整")
        source = entry.get("source", "api")
        if source not in ("api", "fxembed" if platform == "x" else "studio"):
            raise ValueError("数据源不适用于该平台")
        result[platform] = (None, {"platform": platform, **entry})
    return result


def _parameters(platform, entry):
    fields = {"source", "account", "id"} if platform == "x" else {"source", "account"}
    if not isinstance(entry, dict) or set(entry) != fields:
        raise ValueError("账号配置字段有误")
    if entry["source"] != ("fxembed" if platform == "x" else "studio"):
        raise ValueError("账号来源不匹配")
    account = entry["account"]
    if not isinstance(account, str) or not account or "@" in account or any(c.isspace() for c in account):
        raise ValueError("账号格式有误")
    if platform == "youtube":
        return {}
    number = entry["id"]
    if not isinstance(number, str) or not number.isascii() or not number.isdigit():
        raise ValueError("账号 ID 须为数字字符串")
    return {"id": number}


def _snapshot(platform, entry, rows):
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError("策略应返回一条记录")
    row = rows[0]
    extra = (
        {"username", "following", "posts"} if platform == "x" else {"views_28d", "watch_hours_28d", "net_28d"}
    )
    if set(row) != {"account_id", "name", "followers"} | extra:
        raise ValueError("指标字段不匹配")
    if row["account_id"] != entry.get("id", entry["account"]) or (
        platform == "x" and row["username"] != entry["account"]
    ):
        raise ValueError("账号不匹配，请检查配置及当前登录账号")
    if not isinstance(row["name"], str) or not row["name"].strip():
        raise ValueError("缺少账号名称")
    # Reject booleans and out-of-range integers before either record reaches SQLite.
    for key in row.keys() - {"name", "account_id", "username", "watch_hours_28d"}:
        minimum = -(2**63) if key == "net_28d" else 0
        if type(row[key]) is not int or not minimum <= row[key] < 2**63:
            raise ValueError("指标值无效")
    if platform == "youtube":
        hours = row["watch_hours_28d"]
        if type(hours) is not float or not math.isfinite(hours) or hours < 0:
            raise ValueError("观看时长无效")
    return dict(row, platform=platform, source=entry["source"])


def _failure(bundle, reason):
    # Relearning only needs revision metadata. Never persist page text, routes, IDs or exceptions.
    manifest = load_json(bundle / "manifest.json")
    return {
        "state": "NEEDS_RELEARNING",
        "passed": False,
        "version": manifest["version"],
        "policy_sha256": manifest["policy_sha256"],
        "spec_sha256": manifest["spec_sha256"],
        "request": {"case": "live", "params": {}},
        "errors": [reason],
    }


def collect(app, root, day, inputs, *, demo, paired=False):
    results, errors = [], {}
    expected = {} if paired else None
    root.mkdir(parents=True, exist_ok=True)
    for platform in PLATFORMS:
        case, params = inputs[platform]
        try:
            bundle = app
            if paired:
                bundle = app / platform
                entry = params
                try:
                    params = _parameters(platform, entry)
                except ValueError as exc:
                    errors[platform] = str(exc)
                    continue
                expected[platform] = (entry.get("id", entry["account"]), entry["source"])
            outcome = run_bundle(bundle, case, params)
            reason = "策略未通过核验"
            if paired and outcome["passed"] is True:
                try:
                    results.append(_snapshot(platform, entry, outcome.get("result")))
                    continue
                except ValueError as exc:
                    reason = str(exc)
            if paired or not outcome["passed"]:
                log = root / f"failure-{day}-{platform}.json"
                save(log, _failure(bundle, reason) if paired else outcome)
                errors[platform] = f"{reason}。如需重新教学，请使用 {log.name}"
                continue
            row = outcome["result"]
            if row["platform"] != platform:
                raise ValueError("Unexpected platform")
            results.append(row)
        except Unavailable as exc:
            if not paired:
                errors[platform] = str(exc)
            elif platform == "youtube":
                errors[platform] = "暂时不可用，请检查浏览器连接和登录状态"
            else:
                errors[platform] = "公开统计暂时不可用，请检查网络或稍后重试"
        except (OSError, ValueError, TypeError, KeyError, RuntimeError):
            errors[platform] = "配置或运行文件有误，请检查本地版本"
    data = record_day(root, day, results, errors, demo=demo, expected=expected)
    summary = {
        "finished": datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": data["status"],
        "date": day,
        "demo": demo,
        "accounts": {
            name: {k: row[k] for k in ("source", "followers", "delta_1d", "delta_7d", "stale")}
            for name, row in data["accounts"].items()
        },
        "errors": errors,
        "report": data["html"],
    }
    pending = root / "latest.tmp"
    save(pending, summary)
    pending.replace(root / "latest.json")
    for suffix in ("html", "md", "json"):
        source = root / "reports" / f"{day}.{suffix}"
        copy = root / f"latest-{suffix}.tmp"
        copy.write_bytes(source.read_bytes())
        copy.replace(root / f"report.{suffix}")
    return summary


def demo_days():
    for i in (1, 2, 3):
        yield f"2026-12-{26 + i}", {"x": (f"x-d{i}", {}), "youtube": (f"yt-d{i}", {})}


def main():
    parser = argparse.ArgumentParser(description="自媒体账号日报")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--config", type=Path)
    mode.add_argument("--demo", action="store_true")
    parser.add_argument("--out", type=Path, required=True, help="Root directory for live/ and demo/")
    args = parser.parse_args()
    root = args.out.resolve() / ("demo" if args.demo else "live")
    root.mkdir(parents=True, exist_ok=True)
    try:
        paired = not (APP / "manifest.json").is_file()
        if args.demo:
            if paired:
                raise ValueError("模拟数据需要示例模板")
            batches = demo_days()
        else:
            batches = [(date.today().isoformat(), requests(load_json(args.config), paired=paired))]
        status = 0
        for day, inputs in batches:
            summary = collect(APP, root, day, inputs, demo=args.demo, paired=paired)
            if sys.stdout:
                print(json.dumps(summary, ensure_ascii=False, indent=2))
            if summary["status"] != "ok":
                status = 3
        return status
    except Exception as exc:
        # pythonw has no console. Never serialize exception bodies containing account data or URLs.
        summary = {
            "finished": datetime.now().astimezone().isoformat(timespec="seconds"),
            "status": "error",
            "reason": type(exc).__name__,
        }
        save(root / "latest.json", summary)
        if sys.stderr:
            print(json.dumps(summary), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
