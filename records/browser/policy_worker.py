"""Policy process. Its only input is a task and a line-oriented browser connection."""

import ast
import base64
import builtins
import io
import json
import sys

ALLOWED = {"re", "math", "datetime", "calendar", "collections"}


def checked_import(name, *args, **kwargs):
    if name not in ALLOWED:
        raise ImportError(name)
    return builtins.__import__(name, *args, **kwargs)


def load(source):
    tree = ast.parse(source, "policy.py")
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise ValueError("不支持私有属性")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise ValueError("不支持特殊变量")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
            if not set(names) <= ALLOWED or any(a.name.startswith("_") for a in node.names):
                raise ValueError("不支持的导入")
    safe = {
        n: getattr(builtins, n)
        for n in (
            "abs all any bool bytes chr dict enumerate filter float format frozenset int isinstance "
            "iter len list map max min next ord pow range reversed round set slice sorted str sum "
            "tuple type zip Exception RuntimeError AssertionError ValueError TypeError StopIteration "
            "KeyError IndexError AttributeError TimeoutError divmod repr"
        ).split()
    }
    ns = {"__builtins__": dict(safe, __import__=checked_import)}
    exec(compile(tree, "policy.py", "exec"), ns)
    return ns["act"]


def request(op, *args):
    print(json.dumps([op, *args]), flush=True)
    return json.loads(sys.stdin.readline())


class UI:
    def view(self):
        return request("view")

    def click(self, ref):
        request("click", ref)

    def fill(self, ref, text):
        request("fill", ref, text)

    def select(self, ref, text):
        request("select", ref, text)

    def wait(self, ms):
        request("wait", ms)

    def canvas(self):
        from PIL import Image

        return Image.open(io.BytesIO(base64.b64decode(request("canvas")))).convert("RGB")

    def tap(self, x, y):
        request("tap", x, y)


if __name__ == "__main__":
    code, task = json.loads(sys.stdin.readline())
    answer = load(code)(UI(), task)
    print(json.dumps(["done", answer]), flush=True)
