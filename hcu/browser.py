"""Execute a small UI protocol against a caller-provided, already prepared page."""

import json
import math
import os
import subprocess
import sys
import threading
from pathlib import Path
from time import monotonic
from urllib.parse import urljoin, urlsplit

from . import Unavailable


ACTIONS = frozenset({"view", "wait", "follow", "click", "fill", "select", "tap"})
MAX_ACTIONS = 70
TIMEOUT = 20
NAVIGATION_MS = 12000

# Keep real element handles in the page. Only the serializable observation crosses
# the worker boundary. No attributes or functions are installed in the website.
SNAPSHOT = """() => {
  const root = document.querySelector('dialog[open]') || document.body || document.documentElement
  const visible = e => e.getClientRects().length && getComputedStyle(e).visibility === 'visible'
  const nodes = [...root.querySelectorAll(
      'input,button,select,textarea,a[href],[contenteditable="true"],[role="button"],[role="link"]'
  )].filter(visible)
  const controls = nodes.map((e, i) => {
    const role = e.getAttribute('role') || (
      e.localName === 'input' ? (['checkbox','radio','button','submit'].includes(e.type) ? e.type : 'textbox')
      : e.localName === 'textarea' || e.isContentEditable ? 'textbox'
      : e.localName === 'select' ? 'combobox' : e.localName === 'a' ? 'link' : e.localName
    )
    const name = e.getAttribute('aria-label') || e.labels?.[0]?.innerText.trim()
      || (e.localName !== 'select' && e.innerText?.trim()) || e.placeholder || e.title || ''
    const href = e instanceof HTMLAnchorElement && ['http:', 'https:'].includes(e.protocol)
      && !e.username && !e.password ? e.href : ''
    const nearby = href && (e.closest('li,tr,article,p') || e.parentElement)
    const context = nearby && nearby !== root ? (nearby.innerText || '').trim().slice(0, 280).toWellFormed() : ''
    return {ref: i + 1, role, name, href, context, value: e.type === 'password' ? '' : e.value || '',
      disabled: e.matches(':disabled,[aria-disabled="true"]'),
      options: [...(e.options || [])].map(o => o.label), row: e.closest('tr')?.innerText || ''}
  })
  const tables = [...root.querySelectorAll('table')].filter(visible).map(table =>
    [...table.rows].map(row => [...row.cells].map(cell => cell.innerText)))
  return {nodes, view: {url: location.href, title: document.title, text: root.innerText || '', controls, tables}}
}"""


def observe(page):
    return page.evaluate(f"() => ({SNAPSHOT})().view")


def _origin(url):
    try:
        parts = urlsplit(url)
        if (
            parts.scheme in ("http", "https")
            and parts.hostname
            and parts.username is None
            and "\\" not in url
        ):
            port = parts.port if parts.port is not None else (443 if parts.scheme == "https" else 80)
            return parts.scheme, parts.hostname, port
    except ValueError:
        pass
    return None


class _PublicNavigation:
    """Only a host-requested document may navigate the main frame."""

    def __init__(self, page, url):
        self.origin = _origin(url)
        if not self.origin:
            raise RuntimeError("需要无凭据的 HTTP(S) 地址")
        self.page = page
        self.pending = None
        page.context.route("**/*", self._route)
        page.context.route_web_socket("**/*", lambda ws: ws.close())

    def _route(self, route):
        request = route.request
        if request.method != "GET" or _origin(request.url) != self.origin:
            return route.abort()
        if request.is_navigation_request():
            response = self.pending
            if (
                not response
                or request.url != response.url.partition("#")[0]
                or request.frame != self.page.main_frame
            ):
                return route.abort()
            self.pending = None
            headers = response.headers
            # The browser applies this extra policy to subresource redirects as well.
            csp = (
                "default-src 'self' 'unsafe-inline' data:; connect-src 'self'; "
                "sandbox allow-scripts allow-same-origin; form-action 'none'; "
                "object-src 'none'; worker-src 'none'; frame-src 'none'"
            )
            existing = headers.get("content-security-policy")
            headers["content-security-policy"] = f"{existing}, {csp}" if existing else csp
            return route.fulfill(response=response, headers=headers)
        # Let Chromium own subresource lifetimes across navigation and closure.
        return route.continue_()

    def goto(self, url, timeout):
        from playwright.sync_api import Error

        deadline = monotonic() + timeout / 1000

        def remaining():
            return max(1, int((deadline - monotonic()) * 1000))

        # Playwright routing sees only the first hop. Fetch each document once,
        # verify every redirect, then render the final response at its real URL.
        try:
            for _ in range(10):
                if _origin(url) != self.origin:
                    raise RuntimeError("只能打开同源 HTTP(S) 链接")
                if "#" in url and url.partition("#")[0] == self.page.url.partition("#")[0]:
                    self.page.goto(url, wait_until="domcontentloaded", timeout=remaining())
                    return
                response = self.page.request.get(url, max_redirects=0, timeout=remaining())
                try:
                    headers = response.headers
                    if 300 <= response.status < 400 and "location" in headers:
                        url = urljoin(url, headers["location"])
                        continue
                    if not response.ok:
                        raise Unavailable(f"HTTP {response.status}")
                    disposition = headers.get("content-disposition", "").strip().lower()
                    mime = headers.get("content-type", "").split(";")[0].strip().lower()
                    if disposition.startswith("attachment") or mime == "application/octet-stream":
                        raise RuntimeError("不允许下载文件")
                    self.pending = response
                    self.page.goto(url, wait_until="domcontentloaded", timeout=remaining())
                    return
                finally:
                    self.pending = None
                    response.dispose()
            raise Unavailable("重定向次数过多")
        except (Error, OSError) as exc:
            raise Unavailable(str(exc)[:500]) from exc


def open_public(page, url):
    """Start a read-only session in a clean browser context."""
    try:
        page._hcu_navigation = _PublicNavigation(page, url)
        page._hcu_navigation.goto(url, NAVIGATION_MS)
    except RuntimeError as exc:
        raise Unavailable(str(exc)) from exc


def _act(page, snapshot, op, args, timeout):
    if op == "wait":
        (ms,) = args
        if type(ms) is not int or not 0 <= ms <= 500:
            raise RuntimeError("wait 需要 0 至 500 之间的整数毫秒")
        page.wait_for_timeout(ms)
    elif op == "tap":
        x, y = args
        if not all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in args):
            raise RuntimeError("tap 需要非负的视口坐标")
        page.mouse.click(x, y)
    else:
        ref = args[0]
        if snapshot is None or type(ref) is not int or ref < 1:
            raise RuntimeError("请先 view，再使用有效的 ref")
        if op == "follow":
            url = snapshot.evaluate(
                """(s, ref) => {
                const e = s.nodes[ref - 1], c = s.view.controls[ref - 1]
                return e?.isConnected && !c.disabled && !e.hasAttribute('download')
                  && e.href === c.href && s.view.url === location.href ? c.href : ''
            }""",
                ref,
            )
            if not url:
                raise RuntimeError("请选择已观察到的有效链接")
            if not hasattr(page, "_hcu_navigation"):
                page._hcu_navigation = _PublicNavigation(page, page.url)
            page._hcu_navigation.goto(url, timeout)
            return
        handle = snapshot.evaluate_handle("(s, ref) => s.nodes[ref - 1]", ref)
        try:
            control = handle.as_element()
            if not control:
                raise RuntimeError("ref 不存在，请重新观察")
            if op == "click":
                control.click(timeout=timeout)
            elif op == "fill":
                control.fill(args[1], timeout=timeout)
            elif op == "select":
                control.select_option(label=args[1], timeout=timeout)
        finally:
            handle.dispose()


def play(page, source: str, params: dict, actions: list[str], trace: list, *, data=None):
    """Restrict actions in the host, regardless of what the policy requests."""
    browser_errors = (OSError, ValueError, TypeError, IndexError, OverflowError)
    if page is None:
        if actions != ["view"]:
            raise RuntimeError("A data policy may only read its input")
    else:
        from playwright.sync_api import Error as BrowserError

        browser_errors += (BrowserError,)
    if not set(actions) <= ACTIONS:
        raise RuntimeError("任务包含未知动作")
    env = {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR", "TMP", "TEMP"}}
    worker = Path(__file__).with_name("worker.py")
    with subprocess.Popen(
        [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(worker)],
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        encoding="utf-8",
    ) as proc:
        end = monotonic() + TIMEOUT
        timer = threading.Timer(TIMEOUT, proc.kill)
        timer.start()
        snapshot = None
        try:
            response = [source, params]
            for step in range(MAX_ACTIONS + 1):
                proc.stdin.write(json.dumps(response, ensure_ascii=False, allow_nan=False) + "\n")
                proc.stdin.flush()
                request = proc.stdout.readline(2_000_000)
                if not request:
                    raise RuntimeError("策略超时或进程提前退出")
                op, *args = json.loads(request)
                if op == "done":
                    return args[0]
                if op == "error":
                    raise RuntimeError(args[0])
                if step == MAX_ACTIONS:
                    raise RuntimeError("超出 UI 操作次数限制")
                entry = {"op": op, "args": args}
                trace.append(entry)
                if op not in actions or (
                    hasattr(page, "_hcu_navigation") and op not in ("view", "wait", "follow")
                ):
                    raise RuntimeError(f"任务未允许 {op}")
                remaining = int((end - monotonic()) * 1000)
                if remaining <= 0:
                    raise RuntimeError("策略执行超时")
                if page is None:
                    response = entry["view"] = {"data": data}
                elif op == "view":
                    if snapshot is not None:
                        snapshot.dispose()
                    snapshot = page.evaluate_handle(SNAPSHOT)
                    response = entry["view"] = snapshot.evaluate("s => s.view")
                else:
                    _act(page, snapshot, op, args, min(NAVIGATION_MS if op == "follow" else 5000, remaining))
                    if op == "follow":
                        snapshot.dispose()
                        snapshot = None
                    response = None
        except browser_errors as exc:
            raise RuntimeError(str(exc)) from exc
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
            if snapshot is not None:
                snapshot.dispose()
