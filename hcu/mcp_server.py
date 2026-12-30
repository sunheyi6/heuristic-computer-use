"""One local stdio session. The workspace is the registry, never a copy of the policies."""

import json
from contextlib import redirect_stdout

import anyio
from jsonschema import Draft202012Validator
from mcp import types
from mcp.server import NotificationOptions, Server
from mcp.server.stdio import stdio_server

from . import Unavailable
from .runtime import digest, load_json
from .task import Task, task_path


TYPES = {str: "string", bool: "boolean", int: "integer", float: "number"}
INVALID = (ValueError, OSError, KeyError, TypeError, AttributeError, IndexError)


def _identity(rows, field):
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError("Expected exactly one record")
    value = rows[0].get(field)
    if type(value) not in (str, int) or not str(value).strip():
        raise ValueError("Expected a stable identifier")
    return value


def _load(home, name, only, pin):
    if only and name not in only:
        raise ValueError("Not selected")
    root = task_path(home, name)
    if root.resolve() != root:
        raise ValueError("Indirect workspace entry")
    task = Task(root)
    if task.data["state"] != "READY" or set(task.spec["actions"]) - {"view", "wait", "follow"}:
        raise ValueError("Not a ready read-only task")
    if type(task.data.get("version")) is not int or task.data["version"] < 1:
        raise ValueError("Invalid task version")
    task.source()
    # Discovery tasks always use the local binding. Never advertise or accept a replacement ID.
    defaults = {} if task.discovery else task.spec["params"]
    properties = {k: {"type": TYPES[type(v)]} for k, v in defaults.items()}
    expected = None
    if pin is not None:
        if not task.discovery:
            raise ValueError("Pinning requires independent review")
        candidate = task.data["active"]
        score = load_json((root / candidate["file"]).with_name("score.json"))
        review = score["review"]
        rows = score["result"]
        fingerprint = digest(json.dumps(rows, sort_keys=True, ensure_ascii=False))
        if (
            not review["passed"]
            or score["candidate"] != candidate
            or fingerprint != review["reference_sha256"]
        ):
            raise ValueError("Missing verified identity")
        expected = _identity(rows, pin)
    tool = types.Tool(
        name=name,
        description=task.spec["goal"],
        inputSchema={"type": "object", "properties": properties, "additionalProperties": False},
        annotations=types.ToolAnnotations(readOnlyHint=True, openWorldHint=True),
    )
    return task, tool, expected


def _catalog(home, only, pin):
    tools = []
    for root in sorted(home.glob("*/state.json")):
        try:
            task, tool, _ = _load(home, root.parent.name, only, pin)
        except INVALID:
            continue  # Partial or damaged tasks must not block unrelated tools.
        tools.append((tool, task.data["version"], task.data["active"]["sha256"]))
    return tools


def _error(code):
    return types.CallToolResult(isError=True, content=[types.TextContent(type="text", text=code)])


def _call(home, only, pin, name, arguments):
    try:
        task, tool, expected = _load(home, name, only, pin)
        if not Draft202012Validator(tool.inputSchema).is_valid(arguments):
            return _error("INVALID_ARGUMENTS")
        with task.exclusive():
            result = task.run(None, arguments)
        if not result["passed"]:
            return _error("NEEDS_RELEARNING")
        if pin is not None and _identity(result["result"], pin) != expected:
            return _error("IDENTITY_MISMATCH")
        return {"task": name, "version": result["version"], "result": result["result"]}
    except Unavailable:
        return _error("UNAVAILABLE")
    except Exception:
        # Adapter errors and failure observations may contain private data.
        return _error("TASK_UNAVAILABLE")


async def _serve(home, only, pin):
    server = Server("hcu")
    watching = False

    async def catalog():
        return await anyio.to_thread.run_sync(_catalog, home, only, pin)

    async def watch(session, previous):
        while True:
            await anyio.sleep(1)
            current = await catalog()
            if current != previous:
                await session.send_tool_list_changed()
                previous = current

    @server.list_tools()
    async def list_tools():
        nonlocal watching
        current = await catalog()
        if not watching:
            watching = True
            group.start_soon(watch, server.request_context.session, current)
        return [tool for tool, _, _ in current]

    # The SDK caches schemas. Check against the current definition on every call instead.
    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        return await anyio.to_thread.run_sync(_call, home, only, pin, name, arguments)

    options = server.create_initialization_options(NotificationOptions(tools_changed=True))
    async with stdio_server() as streams, anyio.create_task_group() as group:
        try:
            # The SDK has already captured stdout. Keep adapter prints off the wire.
            with redirect_stdout(None):
                await server.run(*streams, options)
        finally:
            group.cancel_scope.cancel()


def serve(home, only, pin):
    anyio.run(_serve, home, only, pin)
