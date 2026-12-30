"""Learn from a minimal browser observation or a pinned public JSON resource."""

import ast
import json
import math
import re
from decimal import Decimal
from http.client import HTTPException
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import Unavailable
from .browser import play


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def public_fields(template, account, source):
    if not isinstance(account, str) or not re.fullmatch(r"[0-9]{1,24}", account):
        raise ValueError("A public numeric id is required")
    fields = [
        ast.literal_eval(stmt.value)
        for stmt in ast.parse(source).body
        if isinstance(stmt, ast.Assign)
        and len(stmt.targets) == 1
        and isinstance(stmt.targets[0], ast.Name)
        and stmt.targets[0].id == "FIELDS"
    ]
    if len(fields) != 1 or not isinstance(fields[0], dict) or not 1 <= len(fields[0]) <= 32:
        raise ValueError("Define FIELDS as a mapping from names to JSON paths")
    request = Request(template.replace("{id}", account), headers={"User-Agent": "HCU/0.1"})
    try:
        with build_opener(NoRedirect).open(request, timeout=18) as response:
            raw = json.loads(response.read(1_000_000))
    except (OSError, HTTPException, ValueError):
        raise Unavailable("Public data unavailable") from None
    values = {}
    for name, path in fields[0].items():
        current = raw
        if not isinstance(name, str) or not isinstance(path, str):
            raise ValueError("Expected field names and paths")
        for key in path.split("."):
            current = current.get(key) if isinstance(current, dict) else None
        if type(current) not in (str, int, float, bool, type(None)):
            raise ValueError("Select scalar fields only")
        values[name] = current
    return values


def check(rows, data, contract):
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict) or not rows[0]:
        return False
    if contract and (contract["fields"] != sorted(rows[0]) or contract["count"] != 1):
        return False

    # Only observed strings and numbers are eligible. The independent reference checks meaning.
    def compact(value):
        return " ".join(str(value).replace("−", "-").replace(",", "").split())

    values = [compact(v) for v in data.values() if type(v) in (str, int, float)]
    numbers = {n for value in values for n in re.findall(r"(?<![\d.])[+-]?\d+(?:\.\d+)?(?![\d.])", value)}
    for value in rows[0].values():
        if type(value) is str:
            if not value.strip() or not any(compact(value) in field for field in values):
                return False
        elif type(value) in (int, float) and abs(value) < 2**63 and math.isfinite(value):
            if not any(Decimal(n) == Decimal(str(value)) for n in numbers):
                return False
        else:
            return False
    return True


def collect(spec, source, params, *, contract=None):
    if source is None:
        raise ValueError("Explore via the browser skill. Submit only scoped fields for review.")
    actions, route = [], []
    result = dict(case="live", actions=actions, route=route)
    try:
        if spec["backend"] == "chrome":
            from .chrome import capture

            data = capture(spec["url"], source, actions, route)
        else:
            data = public_fields(spec["url"], params["id"], source)
            actions.append("read")
            route.append({"origin": "https://" + spec["url"].split("/", 3)[2]})
        trace = []
        rows = play(None, source, params, ["view"], trace, data=data)
        actions.extend(item["op"] for item in trace)
        if trace and check(rows, data, contract):
            return dict(**result, passed=True, errors=[], result=rows)
    except (SyntaxError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        # Do not serialize DOM text, response fields, account IDs or arbitrary policy exceptions.
        reason = (
            str(exc)
            if re.fullmatch(r"Step [0-9]+: [a-zA-Z0-9_ ]+", str(exc))
            else "Check the learned steps and parser"
        )
    else:
        reason = "The returned fields could not be matched to the observation"
    return dict(**result, passed=False, errors=[reason])
