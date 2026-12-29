"""Single-use approval for one local, synthetic Windows target."""
import asyncio
from time import monotonic

from .risk import SessionRisk
from .session import ActionChain, Intent
from .policy import decide
from .proxy import audit, result, serve


class Guard:
    def __init__(self, path, ui, intent=Intent()):
        self.chain = ActionChain(intent)
        self.path = path
        self.ui = ui
        self.busy = False
        self.stopped = False
        self.clicks = 0
        self.risk = SessionRisk()

    def stop(self):
        self.stopped = True
        self.ui.dismiss("stopped")
        self.ui.status("Stopped. Restart ActionGuard to enable requests.")
        self.log("stop", "emergency_stop", "stopped")

    def log(self, name, reason, outcome):
        event = audit(self.risk, name, reason, outcome, "windows_test_pad")
        if outcome != "pending":
            self.ui.record(event)

    async def handle(self, name, arguments):
        def block(reason):
            self.log(name, reason, "blocked")
            if not self.stopped and reason != "busy":
                self.ui.status("Blocked - " + reason.replace("_", " "))
            return result({"error": reason}, True)

        if self.stopped:
            return block("stopped")
        if self.busy:
            return block("busy")
        self.busy = True
        try:
            args = dict(arguments)
            reason = decide(self.path, name, args)
            if reason != "allow":
                return block(reason)
            point = (args.get("x", 160), args.get("y", 100))
            target = self.ui.detect(point)
            if not target:
                return block("target_unavailable")
            # Compare the pad origin even when inspection and click points differ.
            identity = None
            if self.chain.intent.require_inspection:
                identity = (*target[:3], target[3] - point[0], target[4] - point[1])
            reason = self.chain.check(name, args, identity)
            if reason != "allow":
                return block(reason)
            if name == "click":
                deadline = monotonic() + 20
                answer = await self.ui.ask(point, target, deadline)
                if self.stopped:
                    return block("stopped")
                if answer != "approved":
                    return block(answer)
                reason = decide(self.path, name, args)
                if reason != "allow":
                    return block(reason)
                self.log(name, "allow", "pending")
                if monotonic() >= deadline:
                    return block("expired")
                if self.ui.detect(point) != target:
                    return block("target_changed")
                reason = self.chain.check(name, args, identity)
                if reason != "allow":
                    return block(reason)
                self.chain.begin(name)
                self.ui.mark(point)
                self.clicks += 1
                self.ui.status(f"Approved - {self.clicks} marks placed")
            self.log(name, "allow", "completed")
            self.chain.complete(name, identity)
            return result({"target": "windows_test_pad", "clicks": self.clicks})
        except asyncio.CancelledError:
            self.log(name, "cancelled", "blocked")
            raise
        finally:
            self.ui.dismiss("cancelled")
            self.busy = False


async def run(path, expose, intent=Intent()):
    from .window import Window
    ui = Window()
    guard = Guard(path, ui, intent)
    ui.bind_controls(guard)
    server = asyncio.create_task(serve(guard.handle)) if expose else None
    try:
        while not ui.closed and (server is None or not server.done()):
            ui.root.update()
            await asyncio.sleep(.015)
        if server and server.done():
            await server
    finally:
        if server:
            server.cancel()
            await asyncio.gather(server, return_exceptions=True)
        ui.root.destroy()
