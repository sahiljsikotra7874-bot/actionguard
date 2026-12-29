import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.server import Server
from mcp.server.stdio import stdio_server

from .integrity import catalog_changes
from .risk import SessionRisk
from .session import ActionChain, Intent
from .policy import TOOLS, decide
from .sensitive_data import contains_credentials


def catalog():
    return [types.Tool(name=name, inputSchema=model.model_json_schema())
            for name, model in TOOLS.items()]


def result(data, error=False):
    return types.CallToolResult(isError=error, content=[
        types.TextContent(type="text", text=json.dumps(data))])


async def serve(handler):
    server = Server("actionguard-simulation")

    @server.list_tools()
    async def list_tools():
        return catalog()

    server.call_tool(validate_input=False)(handler)
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


async def mock():
    clicks = 0

    async def handle(name, arguments):
        nonlocal clicks
        TOOLS[name].model_validate(arguments)
        if name == "click":
            clicks += 1
        return result({"target": "simulation", "clicks": clicks})

    await serve(handle)


def process(*args):
    return StdioServerParameters(command=sys.executable,
                                 args=["-m", "actionguard", *args])


def audit(risk, name, reason, outcome, target="simulation", *, changes=None):
    event = dict(time=datetime.now(timezone.utc).isoformat(),
                 tool=name if name in TOOLS else "unknown", target=target,
                 policy_version=1 if reason != "invalid_policy" else None,
                 decision="allow" if reason == "allow" else "block",
                 reason=reason, outcome=outcome)
    if changes:
        event["integrity_changes"] = changes
    event.update(risk.assess(name, reason, outcome, target))
    with Path("audit.jsonl").open("a", encoding="utf8") as stream:
        stream.write(json.dumps(event) + "\n")
    return event


async def proxy(path, intent=Intent()):
    chain = ActionChain(intent)
    lock = asyncio.Lock()
    risk = SessionRisk()
    async with stdio_client(process("mock")) as streams, ClientSession(*streams) as backend:
        await asyncio.wait_for(backend.initialize(), 10)

        async def handle(name, arguments):
            async with lock:
                changes = []
                reason = decide(path, name, arguments)
                if reason == "allow":
                    reason = chain.check(name, arguments)
                if reason == "allow":
                    try:
                        listing = await asyncio.wait_for(backend.list_tools(), 3)
                        changes = catalog_changes(catalog(), listing)
                        if changes:
                            reason = "schema_mismatch"
                        else:
                            # Catalog lookup can outlast the inspection window.
                            reason = chain.check(name, arguments)
                    except Exception:
                        reason = "backend_unavailable"
                try:
                    if reason != "allow":
                        audit(risk, name, reason, "blocked", changes=changes)
                        error = {"error": reason}
                        if changes:
                            error["integrity_changes"] = changes
                        return result(error, True)
                    audit(risk, name, reason, "pending")
                    chain.begin(name)
                    try:
                        reply = await asyncio.wait_for(backend.call_tool(name, arguments), 3)
                    except Exception:
                        audit(risk, name, reason, "unknown")
                        return result({"error": "outcome_unknown"}, True)
                    if contains_credentials(reply.model_dump(mode="json")):
                        audit(risk, name, "sensitive_data_detected", "response_blocked")
                        return result({"error": "sensitive_data_detected"}, True)
                    audit(risk, name, reason, "failed" if reply.isError else "completed")
                    if not reply.isError:
                        chain.complete(name)
                    return reply
                except OSError:
                    return result({"error": "audit_failed"}, True)

        await serve(handle)

