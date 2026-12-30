"""Trusted task adapter. Only the observed text is rendered, never the grading data.

The fixtures preserve separately captured page and API data from commit 715e4fd.
'redesign' is simulated. It reflows the captured topics into cards with a new header.
"""

import json
from datetime import datetime, timedelta, timezone
from html import escape
from http.client import HTTPException
from pathlib import Path
from time import sleep
from urllib.request import urlopen

from playwright.sync_api import Error as BrowserError

from hcu import Unavailable

PAGE = "https://www.douyin.com/share/billboard"
REFERENCE = "https://www.iesdouyin.com/web/api/v2/hotsearch/billboard/word/"
BEIJING = timezone(timedelta(hours=8))
FIXTURES = {
    "snapshot": ("first", "view"),
    "snapshot-holdout": ("second", "view"),
    "redesign": ("first", "redesign"),
    "redesign-holdout": ("third", "redesign"),
}


def prepare(page, case, params):
    if type(params["limit"]) is not int or not 1 <= params["limit"] <= 20:
        raise ValueError("样本支持 1 到 20 条")
    if case != "live":
        name, layout = FIXTURES[case]
        path = Path(__file__).with_name("fixtures") / f"{name}.json"
        data = json.loads(path.read_text("utf-8"))
        view = data[layout]
        page.set_content(
            "<!doctype html><meta charset=utf-8>"
            f"<title>{escape(view['title'])}</title>"
            f"<main style='white-space:pre-wrap'>{escape(view['text'])}</main>"
        )
        return data["reference"]

    for attempt in range(2):
        try:
            response = page.goto(PAGE, wait_until="domcontentloaded", timeout=20000)
            if response and response.ok:
                page.wait_for_function("() => document.body?.innerText.trim().length > 60", timeout=8000)
                if "验证" in page.title() or "请先验证" in page.inner_text("body")[:100]:
                    raise Unavailable("公开榜单暂时需要验证")
                return None
            if response and response.status < 500:
                raise Unavailable(f"公开榜单 HTTP {response.status}")
        except BrowserError as exc:
            if attempt:
                raise Unavailable("浏览器未能加载公开榜单") from exc
        if not attempt:
            sleep(1)
    raise Unavailable("公开榜单暂时不可用")


def _timestamp(value):
    if not isinstance(value, str) or len(value) != 19:
        return None
    try:
        date = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return date.replace(tzinfo=BEIJING) if date.isoformat(" ") == value else None


def _live_reference(stamp, limit):
    # Check the same publication. A feed lag or a network error is not a policy failure.
    for attempt in range(3):
        if attempt:
            sleep(attempt)
        try:
            with urlopen(REFERENCE, timeout=8) as response:
                feed = json.load(response)
        except (OSError, HTTPException, ValueError):
            continue
        if not isinstance(feed, dict) or feed.get("status_code") != 0 or feed.get("active_time") != stamp:
            continue
        words = feed.get("word_list")
        if not isinstance(words, list) or len(words) < limit:
            continue
        rows = []
        for rank, word in enumerate(words[:limit], 1):
            if not isinstance(word, dict):
                break
            title, heat = word.get("word"), word.get("hot_value")
            if not isinstance(title, str) or not title.strip() or type(heat) is not int or heat < 0:
                break
            rows.append({"rank": rank, "title": title, "heat": heat})
        if len(rows) == limit:
            return {"updated_at": stamp, "rows": rows}
    raise Unavailable("未取得同一榜期的完整官方数据，稍后重试")


def _label(value):
    # The chart truncates to thousands, then displays ten-thousands.
    whole, decimal = divmod(value // 1000, 10)
    return f"{whole}.{decimal}万+" if decimal else f"{whole}万+"


def evaluate(case, params, answer, context):
    limit = params["limit"]
    if not isinstance(answer, dict) or set(answer) != {"updated_at", "rows"}:
        return ["未返回完整榜单"]
    stamp = _timestamp(answer["updated_at"])
    if not stamp:
        return ["榜单更新时间格式错误"]
    rows = answer["rows"]
    if not isinstance(rows, list) or len(rows) != limit:
        return ["榜单条数错误"]
    if case == "live":
        context = _live_reference(answer["updated_at"], limit)
        if not -timedelta(minutes=5) <= datetime.now(BEIJING) - stamp <= timedelta(hours=2):
            raise Unavailable("官方榜单时间异常或已过期")
    if answer["updated_at"] != context["updated_at"]:
        return ["榜单更新时间不匹配"]
    if len(context["rows"]) < limit:
        raise Unavailable("独立核验数据不完整")
    errors = []
    for rank, (row, expected) in enumerate(zip(rows, context["rows"]), 1):
        if not isinstance(row, dict) or set(row) != {"rank", "title", "heat"}:
            errors.append(f"第 {rank} 行结构错误")
            continue
        if type(row["rank"]) is not int or row["rank"] != rank or expected["rank"] != rank:
            errors.append(f"第 {rank} 行排名错误")
        if row["title"] != expected["title"]:
            errors.append(f"第 {rank} 行标题错误")
        if row["heat"] != _label(expected["heat"]):
            errors.append(f"第 {rank} 行热度错误")
    return errors
