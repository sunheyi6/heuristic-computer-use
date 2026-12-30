"""Package a verified template or two independent learned policies for daily reporting."""

import argparse
import os
import shutil
import tempfile
from pathlib import Path

from hcu.task import Task, task_path


def _copy_entrypoints(out):
    for name in ("daily.py", "report.py", "schedule.ps1"):
        shutil.copyfile(Path(__file__).with_name(name), out / name)


def _export_pair(home, x, youtube, out):
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Publish only after both READY exports and all shared modules have been checked.
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        app = Path(temp) / "app"
        (app / "hcu").mkdir(parents=True)
        for platform, name, backend in (("x", x, "json"), ("youtube", youtube, "chrome")):
            task = Task(task_path(home, name))
            params = task.spec["params"]
            if task.spec.get("backend") != backend or params != ({"id": ""} if platform == "x" else {}):
                raise ValueError(f"Expected a {backend} task with no stored account")
            bundle = Path(temp) / platform
            with task.exclusive():
                task.export(bundle)
            if set((bundle / "spec").iterdir()) != {bundle / "spec" / "task.json"}:
                raise ValueError("Expected a learned task without template files")
            target = app / platform
            target.mkdir()
            for item in ("spec", "manifest.json", "policy.py"):
                (bundle / item).rename(target / item)
            for module in (bundle / "hcu").glob("*.py"):
                shared = app / "hcu" / module.name
                if shared.exists():
                    if shared.read_bytes() != module.read_bytes():
                        raise ValueError(f"Incompatible runtime module: {module.name}")
                else:
                    module.rename(shared)
        _copy_entrypoints(app)
        app.rename(out)


def export(home, task, out, *, youtube=None):
    if youtube is not None:
        _export_pair(home, task, youtube, out)
        print(out / "daily.py")
        return
    instance = Task(task_path(home, task))
    if instance.spec.get("backend") != "data" or set(instance.spec["params"]) != {
        "source",
        "platform",
        "account",
        "id",
    }:
        raise ValueError("Select a creator task")
    with instance.exclusive():
        instance.export(out)
        _copy_entrypoints(out)
    print(out / "daily.py")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--youtube", help="Pair an X JSON task with this independent Chrome task")
    parser.add_argument("--home", type=Path, default=Path(os.environ.get("HCU_HOME", "workspace")))
    args = parser.parse_args()
    export(args.home, args.task, args.destination, youtube=args.youtube)
