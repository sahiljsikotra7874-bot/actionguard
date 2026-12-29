import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from actionguard.guard import Guard

POINT = {"x": 10, "y": 18}


@pytest.fixture
def guard(tmp_path, monkeypatch):
    path = tmp_path / "policy.yaml"
    path.write_bytes(Path("policies/windows.yaml").read_bytes())
    monkeypatch.chdir(tmp_path)
    ui = Mock()
    ui.detect.return_value = (10, 20, 30, 40, 50)
    ui.ask = AsyncMock(return_value="approved")
    return Guard(path, ui)


@pytest.mark.parametrize("reason", ["expired", "denied", "target_changed"])
def test_refusal(guard, reason):
    guard.ui.ask.return_value = reason
    assert asyncio.run(guard.handle("click", POINT)).isError
    guard.ui.mark.assert_not_called()


def test_single_use(guard):
    guard.ui.ask.side_effect = ["approved", "denied"]
    assert not asyncio.run(guard.handle("click", POINT)).isError
    assert asyncio.run(guard.handle("click", POINT)).isError
    guard.ui.mark.assert_called_once_with((10, 18))


@pytest.mark.parametrize("targets", [[None], [1, 2], [1, None]])
def test_untrusted_target(guard, targets):
    guard.ui.detect.side_effect = targets
    assert asyncio.run(guard.handle("click", POINT)).isError
    guard.ui.mark.assert_not_called()


def test_late_approval(guard, monkeypatch):
    monkeypatch.setattr("actionguard.guard.monotonic", Mock(side_effect=[10, 31]))
    assert asyncio.run(guard.handle("click", POINT)).isError
    guard.ui.mark.assert_not_called()


def test_revocation(guard):
    async def revoke(*args):
        guard.path.write_text("version: 1\nallow: []\ndeny: [click]")
        return "approved"
    guard.ui.ask.side_effect = revoke
    assert asyncio.run(guard.handle("click", POINT)).isError
    guard.ui.mark.assert_not_called()


def test_stop_while_pending(guard):
    async def stop(*args):
        guard.stop()
        return "approved"
    guard.ui.ask.side_effect = stop
    assert asyncio.run(guard.handle("click", POINT)).isError
    assert asyncio.run(guard.handle("click", POINT)).isError
    guard.ui.ask.assert_awaited_once()
    guard.ui.mark.assert_not_called()


def test_overlap_and_cancel(guard):
    async def wait(*args):
        await asyncio.Future()

    async def scenario():
        guard.ui.ask.side_effect = wait
        pending = asyncio.create_task(guard.handle("click", POINT))
        await asyncio.sleep(0)
        assert (await guard.handle("click", POINT)).isError
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        assert not guard.busy
        guard.ui.mark.assert_not_called()

    asyncio.run(scenario())


def test_sensitive_arguments_are_blocked_before_windows_approval(guard):
    reply = asyncio.run(guard.handle("click", {**POINT, "password": "synthetic password"}))
    assert reply.isError
    assert "sensitive_data_detected" in reply.content[0].text
    assert "synthetic password" not in Path("audit.jsonl").read_text()
    guard.ui.detect.assert_not_called()
    guard.ui.ask.assert_not_awaited()
    guard.ui.mark.assert_not_called()


def test_inspection_bound_to_pad_and_single_dispatch(guard):
    from actionguard.session import Intent

    scoped = Guard(guard.path, guard.ui, Intent("click-once", require_inspection=True))
    guard.ui.detect.side_effect = lambda point: (1, 2, 3, *point)
    assert asyncio.run(scoped.handle("click", POINT)).isError
    guard.ui.ask.assert_not_awaited()
    assert not asyncio.run(scoped.handle("inspect_target", {})).isError
    guard.ui.detect.side_effect = lambda point: (1, 2, 4, *point)
    assert asyncio.run(scoped.handle("click", POINT)).isError
    guard.ui.ask.assert_not_awaited()
    assert not asyncio.run(scoped.handle("inspect_target", {})).isError
    guard.ui.ask.side_effect = ["denied", "approved"]
    assert asyncio.run(scoped.handle("click", POINT)).isError
    assert not asyncio.run(scoped.handle("click", POINT)).isError
    assert asyncio.run(scoped.handle("click", POINT)).isError
    guard.ui.mark.assert_called_once_with((10, 18))
