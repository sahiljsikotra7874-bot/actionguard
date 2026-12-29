"""Trusted launch-time constraints and per-session action history."""
from dataclasses import dataclass
from time import monotonic

from .policy import Click


@dataclass(frozen=True)
class Intent:
    mode: str = "policy"
    point: tuple[int, int] | None = None
    require_inspection: bool = False

    def __post_init__(self):
        if self.mode not in ("policy", "inspect-only", "click-once"):
            raise ValueError("Unknown session intent")
        if self.point is not None:
            if self.mode != "click-once":
                raise ValueError("--point requires --intent click-once")
            x, y = self.point
            Click(x=x, y=y)


class ActionChain:
    """Called under the proxy lock or the Windows guard's busy flag."""

    def __init__(self, intent):
        self.intent = intent
        self.inspected_at = None
        self.inspected_target = None
        self.click_attempted = False
        self.uncertain = False

    def check(self, name, args, target=None):
        if name == "inspect_target":
            return "allow"
        if name != "click" or self.intent.mode == "inspect-only":
            return "intent_mismatch"
        if self.intent.point is not None and self.intent.point != (args["x"], args["y"]):
            return "intent_mismatch"
        if self.intent.mode == "click-once" and self.click_attempted:
            return "intent_exhausted"
        if self.uncertain:
            return "outcome_unverified"
        if self.intent.require_inspection:
            if self.inspected_at is None or monotonic() - self.inspected_at >= 30:
                return "inspection_required"
            if self.inspected_target != target:
                return "target_changed"
        return "allow"

    def begin(self, name):
        self.inspected_at = None
        self.inspected_target = None
        if name == "click":
            self.click_attempted = True
            self.uncertain = True

    def complete(self, name, target=None):
        self.uncertain = False
        if name == "inspect_target":
            self.inspected_at = monotonic()
            self.inspected_target = target
