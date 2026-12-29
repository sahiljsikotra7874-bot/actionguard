import asyncio
import json
from pathlib import Path

import pytest

from actionguard.policy import decide
from actionguard.proxy import ClientSession, process, stdio_client

DEFAULT = Path("policies/default.yaml").resolve()
SIM = DEFAULT.with_name("simulation.yaml")


@pytest.mark.parametrize("axis", ["x", "y"])
@pytest.mark.parametrize("value", [-1, 320, None, 0.2, True, "1", [], {}, 999999])
def test_bad_coordinates(axis, value):
    args = {"x": 0, "y": 0}
    args[axis] = value
    assert decide(SIM, "click", args) == "invalid_arguments"


@pytest.mark.parametrize("body", [
    "", "[", "{}", "version: 1", "version: true", "version: 2", "version: 1\nextra: 2",
    "version: 1\nallow: []", "version: 1\ndeny: []", "version: 1\nversion: 1",
    "version: 1\nallow: [shell]"])
def test_bad_policy(tmp_path, body):
    path = tmp_path / "config"
    path.write_text(body + "\nallow: [click]\ndeny: []" if body != "version: 1" else body)
    assert decide(path, "click", dict(x=0, y=0)) == "invalid_policy"


def test_precedence(tmp_path):
    path = tmp_path / "config"
    assert decide(path, "inspect_target", {}) == "invalid_policy"
    path.write_text("version: 1\nallow: [click]\ndeny: [click]")
    assert decide(path, "click", dict(x=0, y=0)) == "denied"
    assert decide(path, "inspect_target", {}) == "denied"


@pytest.mark.parametrize("path,count", [(DEFAULT, 0), (SIM, 1)])
def test_roundtrip(tmp_path, monkeypatch, path, count):
    monkeypatch.chdir(tmp_path)

    async def run():
        async with stdio_client(process("serve", "--policy", str(path))) as streams:
            async with ClientSession(*streams) as client:
                await client.initialize()
                assert (await client.call_tool("secret_name", {})).isError
                assert (await client.call_tool("click", {"x": "secret_value"})).isError
                click = await client.call_tool("click", dict(x=319, y=199))
                assert click.isError == (count == 0)
                reply = await client.call_tool("inspect_target", {})
                assert json.loads(reply.content[0].text)["clicks"] == count

    asyncio.run(run())
    log = Path("audit.jsonl").read_text()
    assert "secret" not in log
    assert "completed" in log
