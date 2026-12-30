"""Runtime shared by the CLI and exported tasks. No teaching or model dependencies."""

import hashlib
import json
from pathlib import Path
from types import ModuleType


from . import Unavailable
from .browser import observe, play


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, value):
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def digest(source):
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def spec_hash(folder):
    entries = []
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            raise ValueError("Task specifications cannot contain symlinks")
        if path.is_file() and "__pycache__" not in path.parts:
            entries.append(
                (path.relative_to(folder).as_posix(), hashlib.sha256(path.read_bytes()).hexdigest())
            )
    return digest(json.dumps(entries))


def checked_source(path, expected):
    source = path.read_text("utf-8")
    if digest(source) != expected:
        raise ValueError("Frozen policy changed. Restore the verified version.")
    return source


def parameters(spec, overrides):
    unknown = overrides.keys() - spec["params"].keys()
    if unknown:
        raise ValueError(f"Unknown parameters: {sorted(unknown)}")
    return {**spec["params"], **overrides}


def adapter_for(folder):
    # The task owner supplies a trusted adapter. Candidate code only runs in the worker.
    path = folder / "adapter.py"
    adapter = ModuleType("adapter")
    adapter.__file__ = str(path.resolve())
    exec(compile(path.read_bytes(), str(path), "exec"), adapter.__dict__)
    return adapter


def approved_case(folder, spec, case):
    if not isinstance(case, str) or not case:
        raise ValueError("Expected a case name")
    if case in {*spec.get("train", []), *spec.get("holdout", []), spec["live"]}:
        return
    if spec.get("backend") in ("public", "chrome", "json"):
        raise ValueError("Discovery tasks only have the live environment")
    if case not in getattr(adapter_for(folder), "FIXTURES", ()):
        raise ValueError(f"Unknown case: {case}")


def trial(browser, folder, spec, case, source, overrides=None, *, private=False, discovery=None):
    params = parameters(spec, overrides or {})
    if spec.get("backend") in ("chrome", "json"):
        from .inputs import collect

        return collect(spec, source, params, **(discovery or {}))
    context = None
    page = None
    data = None
    try:
        public = spec.get("backend") == "public"
        if browser is not None:
            context = browser.new_context(
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
                accept_downloads=False,
                service_workers="block" if public else "allow",
            )
            page = context.new_page()
            page.set_default_timeout(12000)
        if public:
            from .public import browse

            return browse(page, spec, source, **(discovery or {}))
        adapter = adapter_for(folder)
        if page is None:
            data, reference = adapter.prepare_data(case, params)
        else:
            reference = adapter.prepare(page, case, params)
        if source is None:
            return {"case": case, "view": observe(page) if page else {"data": data}}
        trace = []
        try:
            answer = play(page, source, params, spec["actions"], trace, data=data)
        except RuntimeError as exc:
            errors = [str(exc)[-800:]]
            answer = None
        else:
            errors = adapter.evaluate(case, params, answer, reference)
            if not isinstance(errors, list) or not all(isinstance(x, str) for x in errors):
                raise ValueError("evaluate must return a list of error strings")
        if private:
            return {"case": case, "passed": not errors}
        result = {"case": case, "passed": not errors, "errors": errors, "actions": [t["op"] for t in trace]}
        if errors:
            result["view"] = next((s["view"] for s in reversed(trace) if "view" in s), None)
            if result["view"] is None:
                result["view"] = observe(page) if page else {"data": data}
        else:
            result["result"] = answer
        return result
    finally:
        if context:
            context.close()


def execute(folder, spec, requests, source, *, private=False, discovery=None):
    def evaluate_batch(browser):
        return [
            trial(
                browser,
                folder,
                spec,
                req["case"],
                source,
                req.get("params"),
                private=private,
                discovery=discovery,
            )
            for req in requests
        ]

    if spec.get("backend") in ("data", "chrome", "json"):
        return evaluate_batch(None)

    from playwright.sync_api import Error as BrowserError, sync_playwright

    try:
        with sync_playwright() as api:
            return evaluate_batch(api.chromium.launch())
    except BrowserError as exc:
        raise Unavailable(str(exc)[:500]) from exc


def run_bundle(root: Path, case, overrides):
    manifest = load_json(root / "manifest.json")
    folder = root / "spec"
    if spec_hash(folder) != manifest["spec_sha256"]:
        raise ValueError("Task specification changed")
    spec = load_json(folder / "task.json")
    source = checked_source(root / "policy.py", manifest["policy_sha256"])
    case = case or spec["live"]
    if case in manifest["holdout"]:
        raise ValueError("Holdout cases cannot be requested directly")
    approved_case(folder, spec, case)
    request = {"case": case, "params": overrides}
    result = execute(folder, spec, [request], source, discovery={"contract": manifest.get("contract")})[0]
    if not result["passed"]:
        result.update(
            request=request, policy_sha256=manifest["policy_sha256"], spec_sha256=manifest["spec_sha256"]
        )
    return {
        "state": "READY" if result["passed"] else "NEEDS_RELEARNING",
        "version": manifest["version"],
        **result,
    }
