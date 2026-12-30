"""Run one frozen policy in a fresh browser context and an independent process."""

import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from time import monotonic

from cases import grade, make_case

ROOT = Path(__file__).resolve().parent
HTML = (ROOT / "workbench.html").read_text("utf-8")
VIEW = """() => {
  const root = document.querySelector('dialog[open]') || document.body
  const visible = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'
  document.querySelectorAll('[data-ref]').forEach(e=>e.removeAttribute('data-ref'))
  const nodes = [...root.querySelectorAll('input,button,select,textarea,a[href]')].filter(visible)
  const controls = nodes.map((e,i) => {
    const ref = i+1
    e.dataset.ref = ref
    const label = e.labels?.[0]
    const name = e.getAttribute('aria-label') || label?.firstChild?.textContent.trim()
        || e.innerText.trim() || e.placeholder || ''
    return {ref, role:e.localName === 'input'?'textbox':e.localName === 'select'?'combobox':e.localName,
      name, value:e.value || '', disabled:!!e.disabled, options:[...(e.options || [])].map(o=>o.text),
      row:e.closest('tr')?.innerText || ''}
  })
  const tables=[...root.querySelectorAll('table')].filter(visible).map(
    t=>[...t.rows].map(r=>[...r.cells].map(c=>c.innerText)))
  return {text:root.innerText, controls, tables}
}"""


def interact(page, op, args):
    if op == "view":
        return page.evaluate(VIEW)
    if op == "wait":
        page.wait_for_timeout(max(0, min(args[0], 500)))
    elif op in ("click", "fill", "select"):
        control = page.locator(f'[data-ref="{int(args[0])}"]')
        if op == "click":
            control.click()
        elif op == "fill":
            control.fill(args[1])
        else:
            control.select_option(label=args[1])
    elif op in ("canvas", "tap"):
        canvas = page.locator("canvas:visible")
        if op == "canvas":
            return base64.b64encode(canvas.screenshot()).decode("ascii")
        x, y = args
        canvas.click(position={"x": x, "y": y})
    else:
        raise ValueError(op)


def play(source, task, page, trace):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {"PATH", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "TEMP", "TMP", "HOME"}
    }
    with subprocess.Popen(
        [sys.executable, "-B", "-X", "utf8", str(ROOT / "policy_worker.py")],
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
    ) as proc:
        timer = threading.Timer(20, proc.kill)
        timer.start()
        try:
            message = [source, task]
            for _ in range(71):
                proc.stdin.write(json.dumps(message) + "\n")
                proc.stdin.flush()
                line = proc.stdout.readline()
                if not line:
                    raise RuntimeError(proc.stderr.read()[-600:] or "执行超时")
                op, *args = json.loads(line)
                if op == "done":
                    return args[0]
                if len(trace) >= 70:
                    raise RuntimeError("超出操作预算")
                entry = {"op": op, "args": args}
                trace.append(entry)
                message = interact(page, op, args)
                if op == "view":
                    entry["view"] = message
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


def trial(browser, source, spec, capture=None):
    task, config = make_case(**spec)
    context = browser.new_context(viewport={"width": 1040 if config["compact"] else 1200, "height": 820})
    events, downloads, trace = [], [], []
    try:
        context.set_offline(True)
        page = context.new_page()
        page.set_default_timeout(1500)
        page.expose_function("record", lambda data: events.append(data))
        page.on("download", lambda d: downloads.append(d))
        page.set_content(HTML)
        page.evaluate("config => window.mount(config)", config)
        start = monotonic()
        error = answer = None
        try:
            answer = play(source, task, page, trace)
        except Exception as exc:
            error = str(exc)[:650]
        # Wait out submissions and download notifications, including late duplicate writes.
        page.wait_for_timeout(config["delay"] + 65)
        files = [d.path().read_bytes() for d in downloads]
        verdict = grade(task, config, answer, events, files)
        result = dict(
            spec=spec,
            task=task,
            answer=answer,
            events=events,
            downloads=[f.decode("utf-8-sig", "replace") for f in files],
            error=error or verdict,
            actions=len(trace),
            ms=round((monotonic() - start) * 1000),
        )
        if error or verdict:
            result["last_view"] = page.evaluate(VIEW)
        if capture:
            page.screenshot(path=str(capture), full_page=True)
        return result, trace
    finally:
        context.close()
