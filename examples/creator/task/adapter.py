"""Trusted read-only collection. Policy inputs only contain the chosen account metrics."""

import json
import os
import re
import runpy
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from hcu import Unavailable

FIXTURES = json.loads((Path(__file__).parent / "fixtures/cases.json").read_text("utf-8"))["cases"]
METRICS = ("subscribersGained", "subscribersLost", "views", "estimatedMinutesWatched")
TOKEN_URL = "https://oauth2.googleapis.com/token"
CHANNEL_URL = "https://youtube.googleapis.com/youtube/v3/channels"
ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"


class NoRedirect(HTTPRedirectHandler):
    # Never forward a credential-bearing request to a second origin.
    def redirect_request(self, *args):
        return None


def _fetch(label, url, headers, form=None):
    body = urlencode(form).encode("utf-8") if form else None
    try:
        request = Request(url, headers=headers, data=body)
        with build_opener(NoRedirect).open(request, timeout=15) as response:
            data = json.load(response)
    except HTTPError as exc:
        exc.close()
        raise Unavailable(f"{label} HTTP {exc.code}") from None
    except (OSError, HTTPException, ValueError):
        raise Unavailable(f"{label} 网络或响应异常") from None
    if not isinstance(data, dict) or data.get("error") or data.get("errors"):
        raise Unavailable(f"{label} 未返回可用数据")
    return data


def _credential(key):
    return os.environ.get(key, "").strip()


def _x(account):
    username = account.removeprefix("@")
    if not re.fullmatch(r"[A-Za-z0-9_]{1,15}", username):
        raise Unavailable("需要有效的 X 用户名")
    token = _credential("X_BEARER_TOKEN")
    if not token:
        raise Unavailable("缺少 X_BEARER_TOKEN")
    url = f"https://api.x.com/2/users/by/username/{username}?user.fields=public_metrics"
    user = _fetch("X", url, {"Authorization": "Bearer " + token})["data"]
    if user["username"].lower() != username.lower():
        raise Unavailable("X 返回的用户名不匹配")
    return {"platform": "x", "user": {"data": user}}


def _fxembed(account, user_id):
    if not re.fullmatch(r"[0-9]{1,22}", user_id) or not account:
        raise Unavailable("请配置公开的 X 数字账号 ID 和用户名")
    # The public endpoint only receives an ID. No cookies, OAuth or session headers.
    response = _fetch(
        "FxEmbed", f"https://api.fxtwitter.com/2/profile/id:{user_id}", {"User-Agent": "HCU-Creator/0.1"}
    )
    profile = response["user"]
    if (
        response.get("code") != 200
        or str(profile["id"]) != user_id
        or profile["screen_name"].lower() != account.removeprefix("@").lower()
    ):
        raise Unavailable("X 数据与绑定账号不匹配")
    return {
        "platform": "x",
        "profile": {key: profile[key] for key in ("id", "name", "followers", "following", "statuses")},
    }


def _youtube_auth():
    client = {
        field: _credential("YOUTUBE_" + field.upper())
        for field in ("client_id", "client_secret", "refresh_token")
    }
    if any(client.values()):
        if not all(client.values()):
            raise Unavailable("YouTube OAuth 配置不完整")
        reply = _fetch("YouTube OAuth", TOKEN_URL, {}, {**client, "grant_type": "refresh_token"})
        access = _text(reply["access_token"])
        return {"Authorization": "Bearer " + access}
    key = _credential("YOUTUBE_API_KEY")
    if not key:
        raise Unavailable("缺少 YOUTUBE_API_KEY 或 YouTube OAuth 配置")
    return {"X-Goog-Api-Key": key}


def _youtube(account):
    if account.startswith("@") and len(account) > 1:
        selector = {"forHandle": account}
    elif re.fullmatch(r"UC[A-Za-z0-9_-]{22}", account):
        selector = {"id": account}
    else:
        raise Unavailable("需要 YouTube 频道 ID 或 @handle")
    headers = _youtube_auth()
    query = urlencode(
        {"part": "snippet,statistics", "fields": "items(id,snippet/title,statistics)", **selector}
    )
    channel = _fetch("YouTube Data", CHANNEL_URL + "?" + query, headers)
    (item,) = channel["items"]
    channel_id = _text(item["id"])
    if "id" in selector and channel_id != account:
        raise Unavailable("YouTube 返回的频道 ID 不匹配")
    result = {"platform": "youtube", "channel": channel}
    if "Authorization" in headers:
        # Pacific days end by 08:00 UTC even when daylight saving is in effect.
        end = datetime.now(timezone(timedelta(hours=-8))).date() - timedelta(days=1)
        query = urlencode(
            {
                "ids": "channel==" + channel_id,
                "startDate": (end - timedelta(days=13)).isoformat(),
                "endDate": end.isoformat(),
                "dimensions": "day",
                "metrics": ",".join(METRICS),
                "sort": "day",
            }
        )
        result["analytics"] = _fetch("YouTube Analytics", ANALYTICS_URL + "?" + query, headers)
    return result


def _text(value):
    if type(value) is not str or not value.strip():
        raise ValueError
    return value


def _count(value, optional=False):
    if optional and value is None:
        return None
    if type(value) is str and re.fullmatch(r"[0-9]+", value):
        value = int(value)
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError
    return value


def _analytics(raw):
    columns = [col["name"] for col in raw["columnHeaders"]]
    if sorted(columns) != sorted(("day", *METRICS)):
        raise ValueError
    rows = raw.get("rows", [])
    if not isinstance(rows, list):
        raise ValueError
    daily = {}
    for values in rows:
        fields = dict(zip(columns, values, strict=True))
        day = _text(fields["day"])
        if day in daily or date.fromisoformat(day).isoformat() != day:
            raise ValueError
        counts = [_count(fields[name]) for name in METRICS]
        daily[day] = dict(zip(("date", "gained", "lost", "views", "watch_minutes"), [day, *counts]))
    public = {"columnHeaders": [{"name": name} for name in columns], "rows": rows}
    return public, [daily[day] for day in sorted(daily)]


def _project(raw):
    """Whitelist response fields and independently derive the private expected result."""
    platform = raw["platform"]
    view = {"platform": platform}
    ref = dict(platform=platform, following=None, views=None, daily=[])
    if platform == "x" and "profile" in raw:
        p = raw["profile"]
        view["profile"] = {k: p[k] for k in ("id", "name", "followers", "following", "statuses")}
        ref.update(
            account_id=_text(str(p["id"])),
            name=_text(p["name"]),
            followers=_count(p["followers"]),
            following=_count(p["following"]),
            posts=_count(p["statuses"]),
            source="fxembed",
        )
    elif platform == "youtube" and "studio" in raw:
        card = raw["studio"]
        section = _text(card["section"])

        def number(pattern, *, decimal=False):
            match = re.search(pattern, section, re.I | re.M)
            if not match:
                return None
            value = match.group(1).replace(",", "").replace("−", "-")
            return float(value) if decimal else int(value)

        subscribers = number(r"^(?:当前订阅人数|Current subscribers)\s*\n([\d,]+)\s*$")
        if subscribers is None:
            raise Unavailable("后台没有显示准确订阅数，暂不写入")
        view["studio"] = {k: card[k] for k in ("id", "title", "section")}
        ref.update(
            account_id=_text(card["id"]),
            name=_text(card["title"]),
            followers=subscribers,
            source="studio",
            posts=None,
            views_28d=number(r"^(?:观看次数|Views)\s+([\d,]+)\s*$"),
            watch_hours_28d=number(
                r"^(?:观看时长（小时）|Watch time \(hours\))\s+([\d,.]+)\s*$", decimal=True
            ),
            net_28d=number(r"^([+−-]?[\d,]+)\s+(?:过去 28 天内|in last 28 days|in the last 28 days)\s*$"),
        )
    elif platform == "x":
        user = raw["user"]["data"]
        stats = user["public_metrics"]
        whitelisted = ("followers_count", "following_count", "post_count", "tweet_count")
        selected = {k: stats[k] for k in whitelisted if k in stats}
        ref.update(
            account_id=_text(user["id"]),
            name=_text(user["name"]),
            followers=_count(stats["followers_count"]),
            following=_count(stats["following_count"]),
            posts=_count(stats.get("post_count", stats.get("tweet_count"))),
        )
        view["user"] = {"data": {"id": user["id"], "name": user["name"], "public_metrics": selected}}
    elif platform == "youtube":
        (item,) = raw["channel"]["items"]
        stats = item["statistics"]
        hidden = stats.get("hiddenSubscriberCount", False)
        if type(hidden) is not bool:
            raise ValueError
        selected = {k: stats[k] for k in ("videoCount", "viewCount", "hiddenSubscriberCount") if k in stats}
        if "subscriberCount" in stats and not hidden:
            selected["subscriberCount"] = stats["subscriberCount"]
        title = _text(item["snippet"]["title"])
        ref.update(
            account_id=_text(item["id"]),
            name=title,
            posts=_count(stats["videoCount"]),
            followers=_count(selected.get("subscriberCount"), optional=True),
            views=_count(stats.get("viewCount"), optional=True),
        )
        view["channel"] = {"items": [{"id": item["id"], "snippet": {"title": title}, "statistics": selected}]}
        if "analytics" in raw:
            view["analytics"], ref["daily"] = _analytics(raw["analytics"])
    else:
        raise ValueError
    return view, ref


def prepare_data(case, params):
    if case != "live":
        return _project(FIXTURES[case])
    try:
        account = _text(params["account"]).strip()
        source = params.get("source", "api")
        if source == "fxembed" and params["platform"] == "x":
            return _project(_fxembed(account, params["id"]))
        if source == "studio" and params["platform"] == "youtube":
            studio = runpy.run_path(str(Path(__file__).with_name("studio.py")))["studio"]
            return _project(studio(account))
        if source != "api":
            raise Unavailable("账号数据源配置无效")
        if params["platform"] == "x":
            return _project(_x(account))
        if params["platform"] == "youtube":
            return _project(_youtube(account))
        raise Unavailable("平台仅支持 x 和 youtube")
    except (KeyError, ValueError, IndexError, TypeError, AttributeError):
        raise Unavailable("账号参数无效或官方响应缺少必要字段") from None


def evaluate(case, params, answer, context):
    if type(answer) is not dict or answer.keys() != context.keys():
        return ["账号字段不完整"]
    # Canonical JSON distinguishes bool, float and int even inside a nested daily row.
    return [
        f"{key} 与来源不符"
        for key in context
        if json.dumps(answer[key], sort_keys=True) != json.dumps(context[key], sort_keys=True)
    ]
