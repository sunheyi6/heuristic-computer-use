"""Reproduce the handoff with the official MCP client and the existing local report writer."""

import argparse
import asyncio
import os
import sys
from datetime import date
from pathlib import Path

from examples.creator.daily import PLATFORMS, _parameters, _snapshot
from examples.creator.report import record_day
from hcu.runtime import load_json


async def read(home):
    from mcp import ClientSession, StdioServerParameters, stdio_client

    server = StdioServerParameters(
        command=sys.executable,
        env={"OPENCLI_WINDOW": os.getenv("OPENCLI_WINDOW", "background")},
        args=["-B", "-m", "hcu", "--home", str(home.resolve()), "mcp", "--pin", "account_id"],
    )
    async with stdio_client(server) as streams, ClientSession(*streams) as session:
        await session.initialize()
        tools = {tool.name for tool in (await session.list_tools()).tools}
        names = [f"{platform}_metrics" for platform in PLATFORMS]
        if not tools.issuperset(names):
            raise RuntimeError("Both verified metrics tools must be available")
        responses = {}
        for name in names:
            reply = await session.call_tool(name, {})
            if reply.isError or not reply.structuredContent:
                codes = {"INVALID_ARGUMENTS", "UNAVAILABLE", "NEEDS_RELEARNING", "IDENTITY_MISMATCH"}
                message = getattr(reply.content[0], "text", "") if reply.content else ""
                reason = message if message in codes else "TASK_UNAVAILABLE"
                raise RuntimeError(f"Read failed for {name} ({reason})")
            responses[name] = reply.structuredContent
        return responses


def report(responses, config, out, day):
    # Consume only the returned snapshots. Never fetch or guess a missing metric here.
    rows = []
    for platform in PLATFORMS:
        name = f"{platform}_metrics"
        payload = responses[name]
        if payload["task"] != name:
            raise ValueError("Unexpected tool result")
        entry = config[platform]
        _parameters(platform, entry)
        rows.append(_snapshot(platform, entry, payload["result"]))
    return record_day(out, day, rows, {}, demo=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    accounts = load_json(args.config)
    snapshots = asyncio.run(read(args.home))
    print(report(snapshots, accounts, args.out, date.today().isoformat())["html"])
