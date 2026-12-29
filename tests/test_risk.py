import asyncio
import json
from pathlib import Path

from actionguard.proxy import ClientSession, process, stdio_client
from actionguard.risk import SessionRisk

POLICY = Path("policies/simulation.yaml").resolve()


def test_session_window_and_cap(monkeypatch):
    monkeypatch.setattr("actionguard.risk.monotonic", lambda: 10)
    risk = SessionRisk()

    def click(session):
        return session.assess("click", "allow", "completed", "windows_test_pad")["risk_score"]

    assert [click(risk) for _ in range(7)] == [40, 50, 60, 70, 80, 90, 90]
    assert click(SessionRisk()) == 40
    monkeypatch.setattr("actionguard.risk.monotonic", lambda: 20)
    assert click(risk) == 40


def test_audit_scores_over_stdio(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    async def run():
        async with stdio_client(process("serve", "--policy", str(POLICY))) as streams:
            async with ClientSession(*streams) as client:
                await client.initialize()
                assert (await client.call_tool("click", {"password": "synthetic"})).isError
                for _ in range(2):
                    assert not (await client.call_tool("click", {"x": 1, "y": 2})).isError
                assert not (await client.call_tool("inspect_target", {})).isError

    asyncio.run(run())
    events = [json.loads(line) for line in Path("audit.jsonl").read_text().splitlines()]
    assert [event["risk_score"] for event in events] == [100, 25, 25, 35, 35, 5, 5]
    assert [event["recent_clicks"] for event in events] == [0, 0, 0, 1, 1, 0, 0]
