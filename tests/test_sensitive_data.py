import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from actionguard import proxy
from actionguard.sensitive_data import contains_credentials

POLICY = Path("policies/simulation.yaml").resolve()
TOKEN = "ghp_" + "x" * 36


@pytest.mark.parametrize("payload", [
    {"nested": [{"token": f"Credential: {TOKEN}"}]},
    {TOKEN: "used as a key"},
    {"Password": "synthetic password"},
    {"client-secret": "synthetic secret"},
    "sk-proj-" + "x" * 24,
    "AKIA" + "X" * 16,
    "github_pat_" + "x" * 30,
    "-----BEGIN OPENSSH PRIVATE KEY-----",
])
def test_detects_credentials(payload):
    assert contains_credentials(payload)


@pytest.mark.parametrize("payload", [
    {"x": 12, "y": 8},
    {"password": " "},
    "sk-short",
    "Read the password policy.",
])
def test_ignores_benign_data(payload):
    assert not contains_credentials(payload)


def test_blocks_sensitive_request_over_stdio(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    async def run():
        async with proxy.stdio_client(proxy.process("serve", "--policy", str(POLICY))) as streams:
            async with proxy.ClientSession(*streams) as client:
                await client.initialize()
                reply = await client.call_tool("click", {"x": 10, "y": 18, "extra": [TOKEN]})
                assert reply.isError
                assert json.loads(reply.content[0].text) == {"error": "sensitive_data_detected"}
                state = await client.call_tool("inspect_target", {})
                assert json.loads(state.content[0].text)["clicks"] == 0

    asyncio.run(run())
    log = Path("audit.jsonl").read_text()
    assert TOKEN not in log
    events = [json.loads(line) for line in log.splitlines()]
    assert [(event["tool"], event["outcome"]) for event in events if event["tool"] == "click"] == [
        ("click", "blocked"),
    ]


@pytest.mark.parametrize("in_structured_content", [False, True])
def test_blocks_sensitive_backend_reply(tmp_path, monkeypatch, in_structured_content):
    monkeypatch.chdir(tmp_path)
    backend_reply = proxy.result({"message": "clean" if in_structured_content else TOKEN})
    if in_structured_content:
        backend_reply.structuredContent = {"nested": [TOKEN]}
    call_tool = AsyncMock(return_value=backend_reply)
    backend = AsyncMock(call_tool=call_tool)
    backend.list_tools.return_value = proxy.types.ListToolsResult(tools=proxy.catalog())

    @asynccontextmanager
    async def fake_stdio(*args):
        yield ()

    @asynccontextmanager
    async def fake_session(*args):
        yield backend

    async def check_handler(handle):
        reply = await handle("inspect_target", {})
        assert reply.isError
        assert json.loads(reply.content[0].text) == {"error": "sensitive_data_detected"}
        assert reply.structuredContent is None

    monkeypatch.setattr(proxy, "stdio_client", fake_stdio)
    monkeypatch.setattr(proxy, "ClientSession", fake_session)
    monkeypatch.setattr(proxy, "serve", check_handler)
    asyncio.run(proxy.proxy(POLICY))
    call_tool.assert_awaited_once_with("inspect_target", {})
    log = Path("audit.jsonl").read_text()
    assert TOKEN not in log
    assert [json.loads(line)["outcome"] for line in log.splitlines()] == [
        "pending", "response_blocked",
    ]
