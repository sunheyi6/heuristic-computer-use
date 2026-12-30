import re


STEPS = [
    {"menu": "button#avatar-btn[aria-haspopup=true]"},
    {
        "follow": 'ytd-compact-link-renderer a#endpoint[href^="https://studio.youtube.com/"]',
        "origin": "https://studio.youtube.com",
    },
    {"read": {
        "owner": ["ytcp-navigation-drawer #entity-type", "text"],
        "name": ["ytcp-navigation-drawer #entity-name", "text"],
        "current_label": ["ytcd-channel-facts-item .subscribers-title", "text"],
        "current": ["ytcd-channel-facts-item .metric-value-big", "text"],
        "trend": ["ytcd-channel-facts-item .subscribers-trend", "text"],
        "period": ["ytcd-channel-facts-item div.section-subtitle-text", "text"],
        "views_label": ["ytcd-channel-facts-item #metrics-table .metric-row:nth-child(1) .metric-title", "text"],
        "views": ["ytcd-channel-facts-item #metrics-table .metric-row:nth-child(1) .metric-value", "text"],
        "hours_label": ["ytcd-channel-facts-item #metrics-table .metric-row:nth-child(2) .metric-title", "text"],
        "hours": ["ytcd-channel-facts-item #metrics-table .metric-row:nth-child(2) .metric-value", "text"],
    }},
]


def act(ui, task):
    data = ui.view()["data"]
    if not all(data.get(k) for k in STEPS[-1]["read"]):
        return None

    channel = re.fullmatch(r"/channel/(UC[A-Za-z0-9_-]{22})/?", data.get("path", ""))
    name = data["name"].strip()
    if not channel or not name:
        return None
    if data["owner"] not in ("我的频道", "Your channel"):
        return None
    if data["current_label"] not in ("当前订阅人数", "Current subscribers"):
        return None
    if not re.fullmatch(r"过去\s*28\s*天|Last 28 days", data["period"]):
        return None
    if data["views_label"] not in ("观看次数", "Views"):
        return None
    if data["hours_label"] not in ("观看时长（小时）", "Watch time (hours)"):
        return None

    number = r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)"
    trend = re.fullmatch(
        r"([+−-]?" + number + r")\s*(?:过去\s*28\s*天内|in last 28 days)",
        data["trend"],
    )
    if not trend or not all(re.fullmatch(number, data[k]) for k in ("current", "views")):
        return None
    if not re.fullmatch(number + r"(?:\.[0-9]+)?", data["hours"]):
        return None

    return [{
        "account_id": channel.group(1),
        "name": name,
        "followers": int(data["current"].replace(",", "")),
        "views_28d": int(data["views"].replace(",", "")),
        "watch_hours_28d": float(data["hours"].replace(",", "")),
        "net_28d": int(trend.group(1).replace("−", "-").replace(",", "")),
    }]
