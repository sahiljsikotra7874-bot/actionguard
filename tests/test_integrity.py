import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from mcp import types

from actionguard import proxy
from actionguard.integrity import catalog_changes

POLICY = Path("policies/simulation.yaml").resolve()


@pytest.mark.parametrize("field,value,change", [
    ("description", "synthetic", "description_changed"),
    ("inputSchema", {"type": "string"}, "input_schema_changed"),
    ("outputSchema", {"type": "object"}, "output_schema_changed"),
    ("annotations", types.ToolAnnotations(destructiveHint=True), "annotations_changed"),
    ("title", "synthetic", "metadata_changed"),
])
def test_tool_changes(field, value, change):
    listing = types.ListToolsResult(tools=proxy.catalog())
    setattr(listing.tools[1], field, value)
    assert catalog_changes(proxy.catalog(), listing) == [change]


def test_catalog_membership_and_pagination():
    tools = proxy.catalog()
    listing = types.ListToolsResult(tools=list(reversed(tools)))
    assert catalog_changes(tools, listing) == []
    extra = types.Tool(name="untrusted", inputSchema={})
    listing = types.ListToolsResult(tools=[tools[0], tools[0], extra], nextCursor="")
    assert catalog_changes(tools, listing) == [
        "duplicate_tool", "incomplete_catalog", "missing_tool", "unexpected_tool",
    ]


def test_drift_between_calls_and_recovery(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    backend = AsyncMock()
    clean = types.ListToolsResult(tools=proxy.catalog())
    changed = clean.model_copy(deep=True)
    changed.tools[1].description = "private synthetic text"
    backend.list_tools.side_effect = [clean, changed, clean]
    backend.call_tool.return_value = proxy.result({"clicks": 0})

    @asynccontextmanager
    async def streams(*args):
        yield ()

    @asynccontextmanager
    async def session(*args):
        yield backend

    async def exercise(handle):
        assert not (await handle("inspect_target", {})).isError
        reply = await handle("inspect_target", {})
        assert reply.isError
        assert json.loads(reply.content[0].text) == {
            "error": "schema_mismatch", "integrity_changes": ["description_changed"],
        }
        assert backend.call_tool.await_count == 1
        assert not (await handle("inspect_target", {})).isError
        assert backend.call_tool.await_count == 2

    monkeypatch.setattr(proxy, "stdio_client", streams)
    monkeypatch.setattr(proxy, "ClientSession", session)
    monkeypatch.setattr(proxy, "serve", exercise)
    asyncio.run(proxy.proxy(POLICY))
    log = Path("audit.jsonl").read_text()
    assert "private synthetic text" not in log
    event = json.loads(log.splitlines()[2])
    assert event["decision"] == "block"
    assert event["risk_score"] == 95
    assert event["integrity_changes"] == ["description_changed"]
