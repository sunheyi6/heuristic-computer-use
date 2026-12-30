"""Task lifecycle. Only a passing candidate can advance the active revision."""

import json
import os
import re
import shutil
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .browser import ACTIONS
from .public import definition, shape
from .runtime import approved_case, checked_source, digest, execute, load_json, parameters, save, spec_hash


def validate(spec):
    for field in ("train", "holdout", "actions"):
        items = spec.get(field)
        if not isinstance(items, list) or not items or not all(isinstance(i, str) and i for i in items):
            raise ValueError(f"Expected a nonempty list of names: {field}")
        if len(set(items)) != len(items):
            raise ValueError(f"Duplicate names in {field}")
    if not isinstance(spec.get("params"), dict) or not all(
        isinstance(spec.get(k), str) and spec[k].strip() for k in ("goal", "live")
    ):
        raise ValueError("Expected goal, live, params")
    if spec.get("backend", "browser") not in ("browser", "data"):
        raise ValueError("Expected browser or data backend")
    if spec.get("backend") == "data" and spec["actions"] != ["view"]:
        raise ValueError("A data task must allow only view")
    if not set(spec["actions"]) <= ACTIONS - {"follow"}:
        raise ValueError(f"Template actions: {sorted(ACTIONS - {'follow'})}")
    if spec["live"] in spec["train"] and set(spec["actions"]) - {"view", "wait"}:
        raise ValueError("Use replay cases for training tasks with write actions")
    if set(spec["holdout"]) & {*spec["train"], spec["live"]}:
        raise ValueError("Holdout must be separate from training and live cases")


def create(root, template=None, *, url=None, goal=None, backend=None, sample_id=None):
    if root.exists():
        raise ValueError(f"Task already exists: {root}")
    folder = root / "spec"
    if sample_id is not None and backend != "json":
        raise ValueError("Use --sample-id only with --json")
    if template is None:
        if not (url and goal):
            raise ValueError("A new public task needs --url and --goal")
        spec = definition(url, goal)
        if backend:
            from .chrome import origin

            if backend not in ("chrome", "json"):
                raise ValueError("Unknown input mode")
            host = origin(url)
            spec.update(backend=backend, actions=["view"])
            if backend == "json":
                if (
                    url.count("{id}") != 1
                    or "{id}" in host
                    or not re.fullmatch(r"[0-9]{1,24}", sample_id or "")
                ):
                    raise ValueError("A JSON task needs {id} in the path and --sample-id DIGITS")
                spec["params"] = {"id": ""}
        folder.mkdir(parents=True)
        save(folder / "task.json", spec)
    else:
        if url or goal or backend:
            raise ValueError("Choose either --from or --url with --goal")
        spec = load_json(template / "task.json")
        validate(spec)
        if not (template / "adapter.py").is_file():
            raise ValueError("Missing trusted adapter.py")
        if root.resolve().is_relative_to(template.resolve()):
            raise ValueError("Keep the workspace outside the task template")
        spec_hash(template)
        shutil.copytree(template, folder, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (root / "attempts").mkdir()
    save(
        root / "state.json",
        dict(
            state="LEARNING",
            sample={"id": sample_id} if sample_id else {},
            version=0,
            attempt=0,
            active=None,
            best=None,
            passed=[],
            train=[{"case": name, "params": {}} for name in spec.get("train", [])],
            holdout=spec.get("holdout", []),
            spec_sha256=spec_hash(folder),
        ),
    )


def task_path(home, name):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", name):
        raise ValueError("Use letters, digits, '-' and '_' for the task name")
    return home / name


class Task:
    def __init__(self, root):
        self.root = root
        self.folder = root / "spec"
        self.state_path = root / "state.json"
        self.data = load_json(self.state_path)
        self.spec = load_json(self.folder / "task.json")
        self.discovery = self.spec.get("backend") in ("public", "chrome", "json")
        self.check_spec()

    def check_spec(self):
        if spec_hash(self.folder) != self.data["spec_sha256"]:
            raise ValueError("Task definition changed. Restore it or initialize a separate task.")

    @contextmanager
    def exclusive(self):
        # Independent teachers must not race when advancing the same policy.
        # Closing the handle (even on process exit) releases the OS lock.
        with (self.root / ".lock").open("a+b") as handle:
            try:
                if os.name == "nt":
                    import msvcrt

                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise ValueError("Task busy. Retry after the previous command exits.") from exc
            if load_json(self.state_path) != self.data:
                raise ValueError("Task changed. Check status before retrying.")
            self.check_spec()
            yield

    def commit(self):
        self.check_spec()
        pending = self.root / "state.new"
        save(pending, self.data)
        pending.replace(self.state_path)

    def status(self):
        if self.data["active"]:
            self.source()
        best = self.data["best"]
        if best and best != self.data["active"]:
            checked_source(self.root / best["file"], best["sha256"])
        return dict(
            task=self.root.name,
            goal=self.spec["goal"],
            url=self.spec.get("url"),
            backend=self.spec.get("backend", "browser"),
            params=self.spec["params"],
            actions=self.spec["actions"],
            live=self.spec["live"],
            **self.data,
        )

    def request(self, case, params):
        if case in self.data["holdout"]:
            raise ValueError("Holdout observations are private")
        approved_case(self.folder, self.spec, case)
        if not isinstance(params, dict):
            raise ValueError("Expected a parameter dictionary")
        parameters(self.spec, params)
        return {"case": case, "params": params}

    def observe(self, case, params):
        if self.discovery:
            self.request(case or "live", params)
            return self.explore([], 0)
        default = self.data["train"][-1]
        req = self.request(case or default["case"], params or ({} if case else default["params"]))
        return execute(self.folder, self.spec, [req], None)[0]

    def source(self):
        active = self.data["active"]
        if not active:
            raise ValueError("No policy has passed yet")
        return checked_source(self.root / active["file"], active["sha256"])

    def explore(self, steps, wait):
        if self.spec.get("backend") in ("chrome", "json"):
            raise ValueError(
                "Use OpenCLI for manual discovery. Teaching accepts the reviewed declarative plan."
            )
        if not self.discovery or not 0 <= wait <= 10:
            raise ValueError("Use explore with a public task and 0–10 half-second waits")
        observation = self._visit(None, steps=steps, wait=wait)
        folder = self.root / "exploration"
        folder.mkdir(exist_ok=True)
        now = datetime.now(timezone.utc)
        log = folder / (now.strftime("%Y%m%dT%H%M%S%fZ") + ".json")
        save(
            log,
            dict(
                time=now.isoformat(),
                steps=steps,
                wait=wait,
                trace=observation.pop("trace"),
                errors=observation["errors"],
            ),
        )
        return dict(**observation, log=str(log))

    def _visit(self, source, **options):
        return execute(
            self.folder,
            self.spec,
            [self.request("live", self.data.get("sample", {}))],
            source,
            discovery=options,
        )[0]

    def _candidate(self, source, teacher):
        attempt = self.data["attempt"] + 1
        while (self.root / "attempts" / f"{attempt:04d}").exists():
            attempt += 1
        folder = self.root / "attempts" / f"{attempt:04d}"
        folder.mkdir()
        path = folder / "policy.py"
        path.write_text(source, "utf-8", newline="\n")
        candidate = dict(file=path.relative_to(self.root).as_posix(), sha256=digest(source), teacher=teacher)
        return attempt, folder, candidate

    def _submit(self, source, teacher):
        result = self._visit(source)
        attempt, folder, candidate = self._candidate(source, teacher)
        score = dict(
            attempt=attempt, candidate=candidate, time=datetime.now(timezone.utc).isoformat(), **result
        )
        save(folder / "score.json", score)
        self.data.update(attempt=attempt, feedback=(folder / "score.json").relative_to(self.root).as_posix())
        if result["passed"]:
            self.data.update(state="REVIEW", best=candidate)
        self.commit()
        return dict(state=self.data["state"], feedback=self.data["feedback"], **score)

    def verify(self, expected, attempt):
        state = self.data
        if not self.discovery or state["state"] != "REVIEW" or attempt != state["attempt"]:
            raise ValueError("Verify the current REVIEW attempt only")
        candidate = state["best"]
        source = checked_source(self.root / candidate["file"], candidate["sha256"])
        score_path = self.root / state["feedback"]
        score = load_json(score_path)
        if not isinstance(expected, list) or not expected:
            raise ValueError("Supply an independently observed JSON list")
        result = self._visit(source)
        errors = result["errors"]
        if not errors and (score["result"] != expected or result["result"] != expected):
            errors.append("Independent records, submitted result and fresh execution must agree in order")
        review = dict(
            attempt=attempt,
            passed=not errors,
            errors=errors,
            reference_sha256=digest(json.dumps(expected, sort_keys=True, ensure_ascii=False)),
            route=result["route"],
            time=datetime.now(timezone.utc).isoformat(),
        )
        if errors:
            state.update(state="LEARNING")
        else:
            state.update(
                state="READY", version=state["version"] + 1, active=candidate, contract=shape(expected)
            )
        save(score_path, dict(**score, review=review))
        self.commit()
        return dict(state=state["state"], version=state["version"], **review)

    def teach(self, source, teacher):
        state = self.data
        if state["state"] == "REVIEW":
            raise ValueError("Use verify to review the current attempt before teaching again")
        if state["state"] != "LEARNING":
            raise ValueError("Use relearn to start a new teaching round")
        if not source.strip():
            raise ValueError("Empty policy")
        if state["active"]:
            self.source()
        if self.discovery:
            return self._submit(source, teacher)
        train = state["train"]
        trials = execute(self.folder, self.spec, train, source)
        passed = [i for i, t in enumerate(trials) if t["passed"]]
        previous = set(state["passed"])
        regressions = sorted(previous - set(passed))
        improved = set(passed) > previous
        holdout = []
        if len(passed) == len(train):
            hidden = [{"case": name} for name in state["holdout"]]
            holdout = execute(self.folder, self.spec, hidden, source, private=True)
        ready = bool(holdout) and all(row["passed"] for row in holdout)
        attempt, folder, candidate = self._candidate(source, teacher)
        # Record only pass/fail on holdout, never its page, reference or candidate output.
        summary = dict(
            attempt=attempt,
            based_on=state["version"],
            candidate=candidate,
            passed=len(passed),
            total=len(train),
            regressed=regressions,
            holdout_passed=sum(row["passed"] for row in holdout),
            holdout_total=len(state["holdout"]),
            promoted=ready,
            time=datetime.now(timezone.utc).isoformat(),
        )
        for row in trials:
            row.pop("result", None)
        save(folder / "score.json", dict(**summary, requests=train, trials=trials, holdout=holdout))
        state.update(attempt=attempt, feedback=(folder / "score.json").relative_to(self.root).as_posix())
        if improved or ready:
            state.update(best=candidate, passed=passed)
        if ready:
            state.update(state="READY", active=candidate, version=state["version"] + 1)
        self.commit()
        return dict(
            **summary,
            state=state["state"],
            version=state["version"],
            feedback=state["feedback"],
            errors=[row["errors"] for row in trials if not row["passed"]],
        )

    def run(self, case, params):
        if self.data["state"] != "READY":
            raise ValueError(f"Execution requires READY. Current status: {self.data['state']}")
        request = self.request(case or self.spec["live"], params)
        if self.discovery:
            request["params"] = {**self.data.get("sample", {}), **params}
            result = execute(
                self.folder,
                self.spec,
                [request],
                self.source(),
                discovery={"contract": self.data["contract"]},
            )[0]
        else:
            result = execute(self.folder, self.spec, [request], self.source())[0]
        if not result["passed"]:
            filename = f"failure-v{self.data['version']}.json"
            save(self.root / filename, dict(request=request, **result))
            self.data.update(state="NEEDS_RELEARNING", failed=request, feedback=filename)
            self.commit()
        return dict(state=self.data["state"], version=self.data["version"], **result)

    def relearn(self, case=None, holdout=None, failure=None):
        state = self.data
        if state["state"] not in ("READY", "NEEDS_RELEARNING"):
            raise ValueError("Already learning")
        self.source()
        failed = state.get("failed")
        if failure:
            if failed:
                raise ValueError("Resolve the current workspace failure first")
            report = load_json(failure)
            if (
                report.get("state") != "NEEDS_RELEARNING"
                or report.get("passed") is not False
                or report.get("version") != state["version"]
                or report.get("policy_sha256") != state["active"]["sha256"]
                or report.get("spec_sha256") != state["spec_sha256"]
            ):
                raise ValueError("Failure must come from the current exported revision")
            req = report["request"]
            failed = self.request(req["case"], req["params"])
        additional = self.request(case, {}) if case else None
        if self.discovery:
            if case or holdout:
                raise ValueError("Public tasks use live exploration and independent verification")
            failed = None
        elif set(self.spec["actions"]) - {"view", "wait"}:
            if case == self.spec["live"]:
                raise ValueError("Use a safe replay case for a task with write actions")
            if failed and failed["case"] == self.spec["live"]:
                if not additional:
                    raise ValueError("Provide --case with a safe replay. Live writes will not be repeated.")
                additional["params"] = failed["params"]
                failed = None
        for req in (failed, additional):
            if req and req not in state["train"]:
                state["train"].append(req)
        if holdout and holdout not in state["holdout"]:
            approved_case(self.folder, self.spec, holdout)
            if holdout in {req["case"] for req in state["train"]} | {self.spec["live"]}:
                raise ValueError("New holdout must be separate")
            state["holdout"].append(holdout)
        if failure:
            state["feedback"] = f"failure-v{state['version']}.json"
            save(self.root / state["feedback"], report)
        state.pop("failed", None)
        state.update(state="LEARNING", best=state["active"])
        self.commit()
        return self.status()

    def export(self, path):
        if self.data["state"] != "READY":
            raise ValueError("Only a READY policy can be exported")
        source = self.source()
        if path.resolve().is_relative_to(self.folder.resolve()):
            raise ValueError("Cannot export inside the pinned specification")
        path.mkdir(parents=True, exist_ok=False)
        (path / "hcu").mkdir()
        for name in ("__init__.py", "browser.py", "worker.py", "runtime.py"):
            shutil.copyfile(Path(__file__).with_name(name), path / "hcu" / name)
        shutil.copyfile(Path(__file__).with_name("standalone.py"), path / "run.py")
        shutil.copytree(self.folder, path / "spec")
        (path / "policy.py").write_text(source, "utf-8", newline="\n")
        manifest = dict(
            version=self.data["version"],
            spec_sha256=self.data["spec_sha256"],
            policy_sha256=self.data["active"]["sha256"],
            holdout=self.data["holdout"],
        )
        if self.discovery:
            modules = {"public": ["public.py"], "chrome": ["inputs.py", "chrome.py"], "json": ["inputs.py"]}
            for module in modules[self.spec["backend"]]:
                shutil.copyfile(Path(__file__).with_name(module), path / "hcu" / module)
            manifest["contract"] = self.data["contract"]
        save(path / "manifest.json", manifest)
        return dict(state="READY", entry=str(path / "run.py"), **manifest)
