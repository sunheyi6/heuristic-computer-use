import re


def count(value):
    if value is None or value == "":
        return None
    return int(str(value).replace(",", ""))


def report(analytics):
    names = [column["name"] for column in analytics.get("columnHeaders", [])]
    daily = []
    for row in analytics.get("rows") or []:
        cells = dict(zip(names, row))
        if not cells.get("day"):
            return None
        daily.append({
            "date": cells["day"],
            "gained": count(cells.get("subscribersGained")),
            "lost": count(cells.get("subscribersLost")),
            "views": count(cells.get("views")),
            "watch_minutes": count(cells.get("estimatedMinutesWatched")),
        })
    return sorted(daily, key=lambda item: item["date"])


def studio_metrics(section):
    text = section.lower().replace("−", "-").replace("，", ",")
    text = text.replace("（", "(").replace("）", ")")

    def metric(label, cast=int):
        match = re.search(r"(?:" + label + r")\s*[:：]?\s*(\d[\d,]*(?:\.\d+)?)", text)
        return cast(match.group(1).replace(",", "")) if match else None

    change = re.search(r"([+-])\s*(\d[\d,]*)", text)
    net = count(change.group(1) + change.group(2)) if change else None
    # A flat period has no sign. Keep the period on the same line to
    # distinguish an explicit zero from a subscriber total followed by a heading.
    if net is None and re.search(r"^[ \t]*0[ \t]+[^\d\r\n]*28\s*(?:天|days\b)", text, re.M):
        net = 0
    return {
        "source": "studio",
        "followers": metric(r"当前订阅人数|目前的订阅人数|current\s+subscribers"),
        "views_28d": metric(r"观看次数|观看量|\bviews\b"),
        "watch_hours_28d": metric(r"(?:观看时长|watch\s+time)\s*(?:\(\s*(?:小时|hours?)\s*\))?", float),
        "net_28d": net,
    }


def act(ui, task):
    data = ui.view()["data"]
    platform = data.get("platform")
    result = {
        "platform": platform,
        "followers": None,
        "following": None,
        "posts": None,
        "views": None,
        "daily": [],
    }
    if platform == "x":
        if "profile" in data:
            user = data["profile"]
            result.update({
                "source": "fxembed",
                "followers": count(user.get("followers")),
                "following": count(user.get("following")),
                "posts": count(user.get("statuses")),
            })
        else:
            user = data["user"]["data"]
            metrics = user.get("public_metrics") or {}
            posts = metrics.get("post_count")
            result.update({
                "followers": count(metrics.get("followers_count")),
                "following": count(metrics.get("following_count")),
                "posts": count(metrics.get("tweet_count") if posts is None else posts),
            })
        account_id = user.get("id")
        name = user.get("name")
    elif platform == "youtube":
        if "studio" in data:
            studio = data["studio"]
            account_id = studio.get("id")
            name = studio.get("title")
            result.update(studio_metrics(studio.get("section") or ""))
        else:
            channels = data["channel"].get("items") or []
            if len(channels) != 1:
                return None
            channel = channels[0]
            account_id = channel.get("id")
            name = channel["snippet"].get("title")
            stats = channel.get("statistics") or {}
            if not stats.get("hiddenSubscriberCount"):
                result["followers"] = count(stats.get("subscriberCount"))
            result["posts"] = count(stats.get("videoCount"))
            result["views"] = count(stats.get("viewCount"))
        result["daily"] = report(data.get("analytics") or {})
    else:
        return None
    if account_id is None or not name or result["daily"] is None:
        return None
    result["account_id"] = str(account_id)
    result["name"] = name
    return result
