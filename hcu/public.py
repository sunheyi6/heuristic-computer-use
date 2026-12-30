"""Anonymous discovery from a single starting URL. No website templates or reference code."""

import json
from urllib.parse import urlsplit

from .browser import play

ACTIONS = ["view", "wait", "follow"]


def definition(url, goal):
    origin = urlsplit(url)
    if (
        origin.scheme not in ("http", "https")
        or not origin.hostname
        or origin.username is not None
        or origin.password is not None
        or "\\" in url
        or any(c.isspace() for c in url)
        or not goal.strip()
    ):
        raise ValueError("Provide an HTTP(S) homepage without credentials and a non-empty goal")
    return dict(backend="public", url=url, goal=goal, actions=ACTIONS, params={}, live="live")


# Exploration and deployment share the same worker, observations and navigation limits.
PROBE = """
def act(ui, task):
    page = ui.view()
    for step in task["steps"]:
        links = [c for c in page["controls"] if c["href"]]
        if step.startswith("#") and step[1:].isdigit():
            options = [c for c in links if c["ref"] == int(step[1:])]
        else:
            options = [c for c in links if step in (c["name"], c["href"])]
        if not options or len(set(c["href"] for c in options)) != 1:
            raise ValueError("Expected one observed destination. Use #ref to disambiguate.")
        ui.follow(options[0]["ref"])
        page = ui.view()
    for i in range(task["wait"]):
        ui.wait(500)
    if task["wait"]:
        ui.view()
    return True
"""


def shape(rows):
    return {"fields": sorted(rows[0]), "count": len(rows)}


def _normalize(value):
    return " ".join(value.split())


def check(rows, trace, contract=None):
    """Check provenance and structure only. The independent reader checks the actual goal."""
    if not trace or trace[-1]["op"] != "view":
        return ["Observe the final page before returning its records"]
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict) or not rows[0]:
        return ["Expected a non-empty list of records"]
    if contract and shape(rows) != contract:
        return ["Record count or fields changed since verification"]
    page = trace[-1]["view"]
    text = _normalize(page["text"])
    links = {(c["href"], _normalize(c["name"])) for c in page["controls"] if c["href"]}
    hrefs = {url for url, name in links}
    seen = set()
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or row.keys() != rows[0].keys():
            return [f"Record {i} has inconsistent fields"]
        key = json.dumps(row, sort_keys=True)
        if key in seen:
            return [f"Duplicate record {i}"]
        seen.add(key)
        for field, value in row.items():
            if not field.strip() or not isinstance(value, str) or not value.strip():
                return [f"Return nonempty visible strings in record {i}"]
            if value.startswith(("https://", "http://")):
                if value not in hrefs:
                    return [f"Link {field} in record {i} was not on the final page"]
            elif _normalize(value) not in text and not any(_normalize(value) == label for _, label in links):
                return [f"Field {field} in record {i} was not observed on the final page"]
        if "url" in row and "title" in row and (row["url"], _normalize(row["title"])) not in links:
            return [f"The title and URL of record {i} do not belong to the same link"]
    return []


def browse(page, spec, source, *, steps=(), wait=0, contract=None):
    from .browser import open_public

    open_public(page, spec["url"])
    trace = []
    exploring = source is None
    params = {"steps": steps, "wait": wait} if exploring else {}
    try:
        result = play(page, PROBE if exploring else source, params, ACTIONS, trace)
    except RuntimeError as exc:
        errors = [str(exc)[-800:]]
    else:
        errors = [] if exploring else check(result, trace, contract)
    views = [entry["view"] for entry in trace if "view" in entry]
    route = [{"url": v["url"], "title": v["title"]} for v in views]
    data = dict(case="live", actions=[x["op"] for x in trace], route=route, errors=errors)
    if exploring:
        return dict(**data, passed=not errors, trace=trace, view=views[-1] if views else None)
    if errors:
        return dict(**data, passed=False, view=views[-1] if views else None)
    return dict(**data, passed=True, result=result)
