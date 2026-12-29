import asyncio
import json
from pathlib import Path

import pytest

from actionguard.proxy import ClientSession, process, stdio_client
from actionguard.session import ActionChain, Intent

SIM = Path("policies/simulation.yaml").resolve()
POINT = {"x": 12, "y": 8}


@pytest.mark.parametrize("mode,point", [
    ("unrestricted", None), ("inspect-only", (1, 2)), ("click-once", (320, 0)),
])
def test_invalid_launch_scope(mode, point):
    with pytest.raises(ValueError):
        Intent(mode, point)


def test_unknown_click_requires_successful_inspection():
    chain = ActionChain(Intent())
    chain.begin("click")
    assert chain.check("click", POINT) == "outcome_unverified"
    chain.begin("inspect_target")
    assert chain.check("click", POINT) == "outcome_unverified"
    chain.complete("inspect_target")
    assert chain.check("click", POINT) == "allow"


def test_single_use_survives_unknown_result():
    chain = ActionChain(Intent("click-once"))
    chain.begin("click")
    chain.complete("inspect_target")
    assert chain.check("click", POINT) == "intent_exhausted"


def test_inspection_window(monkeypatch):
    chain = ActionChain(Intent(require_inspection=True))
    monkeypatch.setattr("actionguard.session.monotonic", lambda: 10)
    chain.complete("inspect_target")
    assert chain.check("click", POINT) == "allow"
    monkeypatch.setattr("actionguard.session.monotonic", lambda: 40)
    assert chain.check("click", POINT) == "inspection_required"


@pytest.mark.parametrize("mode", ["inspect-only", "click-once", "policy"])
def test_session_over_stdio(mode, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    flags = ["--intent", mode, "--require-inspection"]
    if mode == "click-once":
        flags.extend(["--point", "12", "8"])

    async def run():
        async with stdio_client(process("serve", "--policy", str(SIM), *flags)) as streams:
            async with ClientSession(*streams) as client:
                async def call(name, args):
                    reply = await client.call_tool(name, args)
                    return json.loads(reply.content[0].text)

                await client.initialize()
                if mode == "inspect-only":
                    await call("inspect_target", {})
                    assert await call("click", POINT) == {"error": "intent_mismatch"}
                    assert (await call("inspect_target", {}))["clicks"] == 0
                    return
                assert await call("click", POINT) == {"error": "inspection_required"}
                await call("inspect_target", {})
                if mode == "click-once":
                    assert await call("click", dict(x=1, y=2)) == {"error": "intent_mismatch"}
                replies = await asyncio.gather(call("click", POINT), call("click", POINT))
                reason = "intent_exhausted" if mode == "click-once" else "inspection_required"
                assert {"error": reason} in replies
                assert (await call("inspect_target", {}))["clicks"] == 1
                if mode == "click-once":
                    assert await call("click", POINT) == {"error": "intent_exhausted"}
                else:
                    assert (await call("click", POINT))["clicks"] == 2

    asyncio.run(run())
    events = [json.loads(row) for row in Path("audit.jsonl").read_text().splitlines()]
    blocked = [e for e in events if e["decision"] == "block"]
    assert blocked and all(e["risk_score"] >= 75 for e in blocked)
