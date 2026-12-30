"""The external teacher uses the same commands as a human task owner."""

import argparse
import json
import os
import sys
from pathlib import Path

from . import Unavailable
from .standalone import check_destination, emit, failure, options
from .task import Task, create, task_path


def parser():
    cli = argparse.ArgumentParser(prog="hcu", description=__doc__)
    cli.add_argument("--home", type=Path, default=Path(os.environ.get("HCU_HOME", "workspace")))
    commands = cli.add_subparsers(dest="command", required=True)

    def command(name, help_text):
        cmd = commands.add_parser(name, help=help_text)
        cmd.add_argument("task")
        return cmd

    mcp = commands.add_parser("mcp", help="Serve verified read-only tasks over MCP stdio")
    mcp.add_argument("--only", nargs="+", metavar="NAME", help="Expose only these task names")
    mcp.add_argument("--pin", metavar="FIELD", help="Require this field to match the verified single row")

    init = command("init", "Start from a homepage and goal, or pin an owner-provided template")
    start = init.add_mutually_exclusive_group(required=True)
    start.add_argument("--from", dest="template", type=Path)
    start.add_argument("--url", help="Public starting URL")
    init.add_argument("--goal", help="What the teacher should gather")
    mode = init.add_mutually_exclusive_group()
    mode.add_argument(
        "--chrome",
        dest="backend",
        action="store_const",
        const="chrome",
        help="Review a learned Chrome observation plan",
    )
    mode.add_argument(
        "--json",
        dest="backend",
        action="store_const",
        const="json",
        help="Read a public JSON endpoint with an {id} placeholder",
    )
    init.add_argument("--sample-id", help="Public identifier for teaching only, omitted from the export")
    explore = command("explore", "Follow observed public links starting at the homepage")
    explore.add_argument(
        "--follow", action="append", default=[], help="Link label, href or #ref. Repeat for each step."
    )
    explore.add_argument(
        "--wait", type=int, default=0, help="Additional half-seconds at the final page (0-10)"
    )
    verify = command("verify", "Match an independent reader's JSON to the candidate and a fresh run")
    verify.add_argument("reference", type=Path)
    verify.add_argument("--attempt", required=True, type=int)
    command("status", "Show the current state and relative paths for handoff")
    view = command("observe", "Inspect a browser observation for teaching")
    view.add_argument("--case")
    view.add_argument("--params", type=json.loads, default={})
    teach = command("teach", "Submit one complete Python candidate for independent evaluation")
    teach.add_argument("policy", help="File path, or - for standard input")
    teach.add_argument("--teacher", default="external", help="Optional provenance label")
    options(command("run", "Run the frozen policy without a teacher"))
    learn = command("relearn", "Keep the old version and add the observed failure to training")
    learn.add_argument("--failure", type=Path, help="Import a failure log from an exported revision")
    learn.add_argument("--case", help="An additional case declared by the task owner")
    learn.add_argument("--holdout", help="Add a fresh private validation case")
    command("export", "Copy a standalone runner to a new directory").add_argument("destination", type=Path)
    return cli


def dispatch(args):
    if args.command == "mcp":
        from importlib.util import find_spec

        if find_spec("mcp") is None:
            raise ValueError('Install MCP support with python -m pip install ".[mcp]"')
        from .mcp_server import serve

        if args.pin is not None and not args.pin.strip():
            raise ValueError("Expected a nonempty identity field")
        for name in args.only or []:
            task_path(args.home, name)
        serve(args.home.resolve(), args.only, args.pin)
        return 0
    root = task_path(args.home, args.task)
    op = args.command
    if op == "init":
        create(
            root, args.template, url=args.url, goal=args.goal, backend=args.backend, sample_id=args.sample_id
        )
    task = Task(root)
    if op in ("init", "status"):
        return emit({"directory": str(root), **task.status()})
    if op in ("observe", "run") and not isinstance(args.params, dict):
        raise ValueError("--params must be a JSON object")
    if op == "observe":
        return emit(task.observe(args.case, args.params))
    if op == "explore":
        return emit(task.explore(args.follow, args.wait))
    if op == "teach":
        source = sys.stdin.buffer.read() if args.policy == "-" else Path(args.policy).read_bytes()
        source = source.decode("utf-8-sig").replace("\r\n", "\n")
    with task.exclusive():
        if op == "verify":
            return emit(task.verify(json.loads(args.reference.read_text("utf-8-sig")), args.attempt))
        if op == "teach":
            return emit(task.teach(source, args.teacher))
        if op == "relearn":
            return emit(task.relearn(args.case, args.holdout, args.failure))
        if op == "run":
            check_destination(args.output, root)
            return emit(task.run(args.case, args.params), args.output)
        if op == "export":
            return emit(task.export(args.destination))
        raise ValueError(op)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        return dispatch(parser().parse_args())
    except (OSError, KeyError, ValueError, Unavailable) as exc:
        return failure(exc)
