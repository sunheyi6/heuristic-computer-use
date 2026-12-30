"""One short-lived Python policy process. Language restrictions are not an OS sandbox."""

import ast
import builtins
import calendar
import collections
import datetime
import json
import math
import re
import sys
import time
from types import SimpleNamespace


def public(module, names):
    return SimpleNamespace(**{name: getattr(module, name) for name in names})


MODULES = {
    "math": public(math, [n for n in dir(math) if not n.startswith("_")]),
    "re": public(re, re.__all__),
    "calendar": public(calendar, calendar.__all__),
    "collections": public(collections, collections.__all__),
    "datetime": public(datetime, datetime.__all__),
    "time": public(time, "time gmtime localtime strftime strptime mktime monotonic".split()),
}
BUILTINS = """
    abs all any bool bytes chr dict divmod enumerate filter float format frozenset
    int isinstance iter len list map max min next ord pow range reversed round set
    slice sorted str sum tuple type zip Exception RuntimeError AssertionError
    ValueError TypeError StopIteration KeyError IndexError AttributeError TimeoutError
    ZeroDivisionError OverflowError
"""


def checked_import(name, *args, **kwargs):
    # datetime.strptime imports this helper with the caller's builtins.
    if name == "_strptime":
        return builtins.__import__(name)
    if name not in MODULES:
        raise ImportError(name)
    return MODULES[name]


def load(source):
    tree = ast.parse(source, "policy.py")
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise ValueError("策略不能访问私有属性")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise ValueError("策略不能访问特殊变量")
        if isinstance(node, ast.Import) and any(alias.name not in MODULES for alias in node.names):
            raise ImportError("Unsupported module")
        if isinstance(node, ast.ImportFrom) and (
            node.level
            or node.module not in MODULES
            or any(a.name.startswith("_") or a.name == "*" for a in node.names)
        ):
            raise ValueError("仅支持从指定标准库显式导入公开成员")
    safe = {name: getattr(builtins, name) for name in BUILTINS.split()}
    scope = {"__builtins__": dict(safe, __import__=checked_import)}
    exec(compile(tree, "policy.py", "exec"), scope)
    if not callable(scope.get("act")):
        raise ValueError("缺少 def act(ui, task)")
    return scope["act"]


def send(*packet):
    print(json.dumps(packet, ensure_ascii=False, allow_nan=False), flush=True)


def request(op, *args):
    send(op, *args)
    return json.loads(sys.stdin.readline())


class UI:
    def view(self):
        return request("view")

    def wait(self, ms):
        request("wait", ms)

    def follow(self, ref):
        request("follow", ref)

    def click(self, ref):
        request("click", ref)

    def fill(self, ref, text):
        request("fill", ref, text)

    def select(self, ref, option):
        request("select", ref, option)

    def tap(self, x, y):
        request("tap", x, y)


if __name__ == "__main__":
    try:
        code, task = json.loads(sys.stdin.readline())
        send("done", load(code)(UI(), task))
    except Exception as exc:
        tb = exc.__traceback__
        line = ""
        while tb:
            if tb.tb_frame.f_code.co_filename == "policy.py":
                line = f"policy.py:{tb.tb_lineno} "
            tb = tb.tb_next
        send("error", f"{line}{type(exc).__name__}: {exc}"[:800])
