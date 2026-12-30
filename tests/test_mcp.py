"""Exercise the optional stdio server through the MCP SDK, with local data only."""

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from importlib.util import find_spec
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from hcu.runtime import save
from hcu.task import Task, create

POLICY = "def act(ui, task): return ui.view()['data']['value']"
ADAPTER = """from hcu import Unavailable

def prepare_data(case, params):
    print("private-adapter-output")
    if params['query'] == 'offline':
        raise Unavailable('private-exception')
    value = [case, params]
    return {'value': value, 'raw': 'private-observation'}, value

def evaluate(case, params, answer, reference):
    return [] if answer == reference and params['query'] != 'fail' else ['private-grader-error']
"""


@unittest.skipUnless(find_spec("mcp"), "Install the optional mcp dependency")
class MCPTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "workspace"
        self.template = Path(temp.name) / "template"
        self.template.mkdir()
        (self.template / "adapter.py").write_text(ADAPTER, "utf-8")
        self.spec = dict(
            goal="Read local data",
            backend="data",
            actions=["view"],
            train=["sample"],
            holdout=["hidden"],
            live="current",
            params={"query": "", "limit": 1, "score": 0.5, "enabled": True},
        )
        save(self.template / "task.json", self.spec)
        create(self.home / "lookup", self.template)
        self.task = Task(self.home / "lookup")

    @asynccontextmanager
    async def connect(self, *args):
        from mcp import ClientSession, StdioServerParameters, stdio_client, types

        self.changed = asyncio.Event()

        async def receive(message):
            if isinstance(message, types.ServerNotification) and isinstance(
                message.root, types.ToolListChangedNotification
            ):
                self.changed.set()

        server = StdioServerParameters(
            command=sys.executable,
            args=["-B", "-X", "utf8", "-m", "hcu", "--home", str(self.home), "mcp", *args],
            cwd=Path(__file__).resolve().parents[1],
        )
        async with stdio_client(server) as streams:
            async with ClientSession(
                *streams, message_handler=receive, read_timeout_seconds=timedelta(seconds=20)
            ) as client:
                info = await client.initialize()
                self.assertTrue(info.capabilities.tools.listChanged)
                yield client

    async def test_live_discovery_and_relearning(self):
        async with self.connect() as client:
            self.assertEqual((await client.list_tools()).tools, [])
            self.assertTrue((await client.call_tool("lookup", {})).isError)
            self.changed.clear()
            await asyncio.to_thread(self.task.teach, POLICY, "test")
            await asyncio.wait_for(self.changed.wait(), 10)
            (tool,) = (await client.list_tools()).tools
            self.assertEqual(tool.name, "lookup")
            self.assertIs(tool.inputSchema["additionalProperties"], False)
            self.assertEqual(
                {k: v["type"] for k, v in tool.inputSchema["properties"].items()},
                {"query": "string", "limit": "integer", "score": "number", "enabled": "boolean"},
            )
            for invalid in ({"case": "hidden"}, {"limit": True}, {"score": False}, {"enabled": "false"}):
                self.assertTrue((await client.call_tool("lookup", invalid)).isError)
            args = {"query": "中文", "limit": 2, "score": 1}
            reply = await client.call_tool("lookup", args)
            self.assertFalse(reply.isError)
            data = reply.structuredContent
            self.assertEqual((data["task"], data["version"]), ("lookup", 1))
            self.assertEqual(data["result"], ["current", self.spec["params"] | args])
            self.task.relearn()
            self.assertTrue((await client.call_tool("lookup", {})).isError)
            self.assertEqual((await client.list_tools()).tools, [])

    async def test_pin_checks_review_and_never_returns_a_different_account(self):
        from hcu.mcp_server import _call

        root = self.home / "metrics"
        create(root, url="https://example.org/", goal="Read counters", backend="chrome")
        task = Task(root)
        reference = [{"account_id": "local-account", "count": 8}]
        outcome = dict(passed=True, result=reference, errors=[], route=[])
        with patch.object(task, "_visit", return_value=outcome):
            task.teach(POLICY, "test")
            async with self.connect("--pin", "account_id") as client:
                self.assertEqual((await client.list_tools()).tools, [])
            task.verify(reference, 1)
        async with self.connect("--pin", "account_id") as client:
            (tool,) = (await client.list_tools()).tools
            self.assertEqual(tool.name, "metrics")
            self.assertNotIn("local-account", tool.model_dump_json())
            self.assertTrue((await client.call_tool("metrics", {"id": "replacement"})).isError)
        with patch("hcu.task.execute", return_value=[outcome]):
            outcome["result"] = [{"account_id": "other-account", "count": 12}]
            reply = _call(self.home, None, "account_id", "metrics", {})
            self.assertTrue(reply.isError)
            self.assertNotIn("other-account", reply.model_dump_json())
            outcome["result"] = [{"account_id": "local-account", "count": 12}]
            reply = _call(self.home, None, "account_id", "metrics", {})
            self.assertEqual(reply["result"][0]["count"], 12)

    async def test_allowlist_and_changed_policy(self):
        await asyncio.to_thread(self.task.teach, POLICY, "test")
        create(self.home / "other", self.template)
        await asyncio.to_thread(Task(self.home / "other").teach, POLICY, "test")
        damaged = Task(self.home / "other")
        del damaged.data["version"]
        save(damaged.state_path, damaged.data)
        async with self.connect() as client:
            self.assertEqual([t.name for t in (await client.list_tools()).tools], ["lookup"])
            self.assertTrue((await client.call_tool("other", {})).isError)
        damaged.data["version"] = 1
        save(damaged.state_path, damaged.data)
        async with self.connect("--only", "lookup") as client:
            self.assertEqual([t.name for t in (await client.list_tools()).tools], ["lookup"])
            self.assertTrue((await client.call_tool("other", {})).isError)
            (self.task.root / self.task.data["active"]["file"]).write_text(POLICY + " # edited", "utf-8")
            self.assertTrue((await client.call_tool("lookup", {})).isError)
            self.assertEqual((await client.list_tools()).tools, [])

    async def test_write_tasks_and_private_failures(self):
        await asyncio.to_thread(self.task.teach, POLICY, "test")
        save(self.template / "task.json", dict(self.spec, backend="browser", actions=["view", "click"]))
        create(self.home / "edit", self.template)
        # Simulate only the browser grading step. The server reads real, pinned READY state.
        with patch("hcu.task.execute", return_value=[{"passed": True}]):
            self.assertTrue(Task(self.home / "edit").teach(POLICY, "test")["promoted"])
        async with self.connect() as client:
            self.assertEqual([t.name for t in (await client.list_tools()).tools], ["lookup"])
            self.assertTrue((await client.call_tool("edit", {})).isError)
            for query, state in (("offline", "READY"), ("fail", "NEEDS_RELEARNING")):
                reply = await client.call_tool("lookup", {"query": query})
                self.assertTrue(reply.isError)
                self.assertNotIn("private-", reply.model_dump_json())
                self.assertEqual(Task(self.task.root).data["state"], state)
            self.assertEqual((await client.list_tools()).tools, [])
