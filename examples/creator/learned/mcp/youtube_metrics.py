import re

STEPS = [
    {"menu": "button#avatar-btn[aria-haspopup]"},
    {"follow": "ytd-compact-link-renderer a[href^='https://studio.youtube.com/']",
     "origin": "https://studio.youtube.com"},
    {"read": {
        "name": ["ytcp-navigation-drawer #entity-name", "text"],
        "subscriber_label": ["ytcd-channel-facts-item .subscribers-title", "text"],
        "subscribers": ["ytcd-channel-facts-item .metric-value-big", "text"],
        "change": ["ytcd-channel-facts-item .subscribers-trend", "text"],
        "period": ["ytcd-channel-facts-item div.section-subtitle-text", "text"],
        "views_label": ["ytcd-channel-facts-item .metric-title:has(+ #metric-0-value)", "text"],
        "views": ["ytcd-channel-facts-item #metric-0-value", "text"],
        "hours_label": ["ytcd-channel-facts-item .metric-title:has(+ #metric-1-value)", "text"],
        "hours": ["ytcd-channel-facts-item #metric-1-value", "text"],
    }},
]


def act(ui, task):
    data = ui.view()["data"]
    channel = re.fullmatch(r"/channel/(UC[A-Za-z0-9_-]{22})/?", data["path"])
    if not channel or not data["name"].strip():
        return None
    if data["subscriber_label"] != "当前订阅人数" or not re.fullmatch(r"过去\s*28\s*天", data["period"]):
        return None
    if data["views_label"] != "观看次数" or data["hours_label"] != "观看时长（小时）":
        return None

    integer = r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)"
    change = re.fullmatch(r"([+-]?" + integer + r")\s*过去\s*28\s*天内", data["change"].replace("−", "-"))
    if not change or not re.fullmatch(integer + r"(?:\.[0-9]+)?", data["hours"]):
        return None
    if not all(re.fullmatch(integer, data[k]) for k in ("subscribers", "views")):
        return None
    return [{
        "account_id": channel.group(1),
        "name": data["name"].strip(),
        "followers": int(data["subscribers"].replace(",", "")),
        "views_28d": int(data["views"].replace(",", "")),
        "watch_hours_28d": float(data["hours"].replace(",", "")),
        "net_28d": int(change.group(1).replace(",", "")),
    }]
