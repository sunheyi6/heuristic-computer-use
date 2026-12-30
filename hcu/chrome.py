"""Run a reviewed sequence of observations in a temporary, signed-in Chrome tab."""

import ast
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from time import sleep
from urllib.parse import urlsplit

from . import Unavailable

# Only selector strings and an enumerated attribute may cross into the browser.
# Never read storage, cookies, input values, form fields, network responses or HTML.
READ = r"""step => {
  const visible = e => e.getClientRects().length && getComputedStyle(e).visibility === 'visible'
  const one = css => {
    const matches = [...document.querySelectorAll(css)].filter(visible)
    return matches.length === 1 ? matches[0] : null
  }
  const safeURL = raw => {
    if (!raw) return ''
    const u = new URL(raw,location.href)
    return u.protocol === 'https:' && !u.username && !u.password ? u.origin + u.pathname : ''
  }
  if (location.origin !== step.at) return {error:'origin'}
  if (step.menu) {
    const e = one(step.menu)
    if (!e) return {pending:null, hidden:document.hidden}
    if (e.closest('form,a[href]') || !e.matches('[aria-haspopup]:not([aria-haspopup="false"])') ||
        e.matches(':disabled,[aria-disabled="true"]')) return {error:'menu'}
    if (e.getAttribute('aria-expanded') !== 'true') e.click()
    return {opened:true}
  }
  if (step.follow) {
    const e = one(step.follow)
    if (!e) return {pending:null, hidden:document.hidden}
    if (!e.matches('a[href]') || e.hasAttribute('download')) return {error:'link'}
    return {target:safeURL(e.href)}
  }
  const data = {path: location.pathname}
  for (const [key,[css,attr]] of Object.entries(step.read)) {
    const e = one(css)
    if (!e || e.matches('input,textarea,select,[contenteditable="true"]')) return {pending:key, hidden:document.hidden}
    let v = ''
    if (attr === 'text') v = e.innerText
    if (attr === 'label') v = e.getAttribute('aria-label')
    if (attr === 'title') v = e.title
    if (attr === 'href') v = safeURL(e.href)
    if (attr === 'src') v = safeURL(e.currentSrc || e.src)
    if (!v?.trim()) return {pending:key, hidden:document.hidden}
    if (v.length > 8000) return {error:'scope'}
    data[key] = v.trim()
  }
  return {data}
}"""


def origin(url):
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or "\\" in url
        or parts.query
        or parts.fragment
        or any(c.isspace() for c in url)
    ):
        raise ValueError("Expected a clean HTTPS address")
    return "https://" + parts.netloc


def plan(source):
    statements = ast.parse(source).body
    plans = [
        ast.literal_eval(node.value)
        for node in statements
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "STEPS"
    ]
    if len(plans) != 1 or not isinstance(plans[0], list) or not 1 <= len(plans[0]) <= 8:
        raise ValueError("Define a single literal STEPS list with 1 to 8 operations")
    steps = plans[0]

    def selector(value):
        return isinstance(value, str) and 0 < len(value) <= 600

    for op in steps[:-1]:
        if isinstance(op, dict) and set(op) == {"menu"} and selector(op["menu"]):
            continue
        if not (
            isinstance(op, dict)
            and set(op) == {"follow", "origin"}
            and selector(op["follow"])
            and isinstance(op["origin"], str)
            and origin(op["origin"]) == op["origin"]
        ):
            raise ValueError("Expected a menu or an observed link with its destination origin")
    last = steps[-1]
    if not isinstance(last, dict) or set(last) != {"read"} or not isinstance(last["read"], dict):
        raise ValueError("The final operation must be read")
    fields = last["read"]
    if not 1 <= len(fields) <= 20:
        raise ValueError("Expected 1-20 scoped fields")
    for key, field in fields.items():
        if (
            not isinstance(key, str)
            or not key.isidentifier()
            or key.startswith("_")
            or key == "path"
            or not isinstance(field, list)
            or len(field) != 2
            or not selector(field[0])
            or field[1] not in ("text", "label", "title", "href", "src")
        ):
            raise ValueError("Invalid read projection")
    return steps


def _command():
    executable = shutil.which("opencli")
    if executable and os.name != "nt":
        return [executable]
    node = shutil.which("node.exe")
    if node and executable:
        package = Path(executable).parent / "node_modules" / "@jackwener" / "opencli"
        if (package / "package.json").is_file():
            program = json.loads((package / "package.json").read_text("utf8"))["bin"]
            return [node, str(package / (program if isinstance(program, str) else program["opencli"]))]
    raise Unavailable("Check Chrome, OpenCLI and Node.js with opencli doctor")


def capture(url, source, actions, route):
    steps = plan(source)
    at = origin(url)
    command = [*_command(), "browser", "hcu-" + uuid.uuid4().hex[:12]]
    allowed = "SYSTEMROOT WINDIR TMP TEMP HOME USERPROFILE LOCALAPPDATA APPDATA PATH PATHEXT OPENCLI_DAEMON_PORT OPENCLI_PROFILE NO_PROXY LANG COMSPEC".split()
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env.update(
        OPENCLI_WINDOW="foreground" if os.getenv("OPENCLI_WINDOW") == "foreground" else "background",
        NODE_NO_WARNINGS="1",
        NO_COLOR="1",
        OPENCLI_BROWSER_CONNECT_TIMEOUT="10",
    )

    def call(*args):
        try:
            proc = subprocess.run(
                [*command, *args],
                capture_output=True,
                timeout=30,
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode == 0:
                return proc.stdout.decode("utf8")
        except (OSError, UnicodeError, subprocess.TimeoutExpired):
            pass
        raise Unavailable("Browser connection failed. Check opencli doctor and the Chrome sign-in.")

    try:
        call("open", url)
        route.append({"origin": at})
        for i, step in enumerate(steps, 1):
            operation = next(k for k in ("menu", "follow", "read") if k in step)
            actions.append(operation)
            script = "(" + READ + ")(" + json.dumps(dict(step, at=at), ensure_ascii=True) + ")"
            for attempt in range(7):
                if attempt:
                    sleep(0.65)
                try:
                    value = json.loads(call("eval", script))
                except ValueError:
                    value = None
                if isinstance(value, dict) and value and "pending" not in value:
                    break
            else:
                # Background tabs can defer rendering until visible. Preserve the verified tool.
                if isinstance(value, dict) and value.get("hidden") is True:
                    raise Unavailable("Chrome tab remained hidden while waiting for a control. Retry later.")
                field = value.get("pending") if isinstance(value, dict) else None
                if field and field in step.get("read", {}):
                    raise RuntimeError(f"Step {i}: missing or ambiguous field {field}")
                raise RuntimeError(f"Step {i}: expected one visible match per selector")
            if value.get("error") == "origin":
                raise Unavailable("The expected site was not reached. Check the signed-in profile.")
            if value.get("error"):
                raise RuntimeError(f"Step {i}: rejected a browser operation")
            if operation == "follow":
                target = value.get("target")
                if not target or origin(target) != step["origin"]:
                    raise RuntimeError(f"Step {i}: wrong destination")
                at = step["origin"]
                call("open", target)
                route.append({"origin": at})
            elif operation == "read":
                return value["data"]
            elif not value.get("opened"):
                raise RuntimeError(f"Step {i}: menu unavailable")
    finally:
        try:
            call("close")
        except Unavailable:
            pass
