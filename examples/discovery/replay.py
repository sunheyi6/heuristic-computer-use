"""Post-experiment stress test. Serve only synthetic articles over loopback."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from hcu.runtime import run_bundle, save
from hcu.task import Task, create

HERE = Path(__file__).resolve().parent
GOAL = json.loads((HERE / "experiment.json").read_text("utf8"))["input"]["goal"]


class Blog(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        edition, changed = self.server.layout
        target = "/bookshelf/" if changed else "/index-02/"
        if self.path not in ("/", target):
            self.send_error(404)
            return
        body = '<aside>Highlights <a href="/featured/">A featured story</a></aside>'
        if self.path == "/":
            label = "Older posts" if changed else "Next"
            body += f'<nav>1 <a href="{target}">2</a> <a href="{target}">{label}</a></nav>'
            title = "Bulletin"
        else:
            title = "Bulletin | Page 2"
            for i, name in enumerate(names(edition), 1):
                url = f"/entry/{edition}-{i}/"
                date = f"2026-06-{20 - i:02}"
                stamp = f"<time>Published {date}</time>" if changed else f'<a href="{url}">{date}</a>'
                body += f'<article><h2><a href="{url}">{name}</a></h2>{stamp}<p>Notes</p></article>'
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(f"<title>{title}</title>{body}".encode())


def names(edition):
    return [f"{edition} · {word}" for word in ("Amber", "Ivory", "Jet", "Ochre", "Peach", "Slate")]


def reference(url, edition):
    return [
        {"title": name, "url": f"{url}entry/{edition}-{i}/"} for i, name in enumerate(names(edition)[:5], 1)
    ]


def require(condition, stage):
    if not condition:
        raise AssertionError(stage)


def replay(server, folder):
    url = f"http://127.0.0.1:{server.server_port}/"
    root = folder / "demo"
    create(root, url=url, goal=GOAL)
    task = Task(root)
    server.layout = ("First", False)
    task.teach((HERE / "v1.py").read_text("utf8"), "original")
    require(task.verify(reference(url, "First"), 1)["passed"], "initial verification")
    first = folder / "first"
    task.export(first)
    server.layout = ("Updated", False)
    require(run_bundle(first, None, {})["result"] == reference(url, "Updated"), "content refresh")
    server.layout = ("Changed", True)
    failure = run_bundle(first, None, {})
    require(failure["state"] == "NEEDS_RELEARNING", "detect layout change")
    log = folder / "failure.json"
    save(log, failure)
    task.relearn(failure=log)
    task.teach((HERE / "v2.py").read_text("utf8"), "repair")
    require(task.verify(reference(url, "Changed"), 2)["passed"], "second verification")
    second = folder / "second"
    task.export(second)
    for changed in (False, True):
        server.layout = ("Fresh", changed)
        require(run_bundle(second, None, {})["result"] == reference(url, "Fresh"), "regression on fresh data")
    print("Offline replay passed: refreshed data, layout failure, repair and both layouts")


if __name__ == "__main__":
    with TemporaryDirectory() as temp, ThreadingHTTPServer(("127.0.0.1", 0), Blog) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            replay(server, Path(temp))
        finally:
            server.shutdown()
            thread.join()
