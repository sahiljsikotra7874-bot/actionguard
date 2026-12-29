from collections import deque
from time import monotonic


MINIMUM_SCORE = {
    "intent_mismatch": 90,
    "intent_exhausted": 85,
    "inspection_required": 75,
    "outcome_unverified": 90,
    "sensitive_data_detected": 100,
    "schema_mismatch": 95,
    "unsupported_tool": 85,
    "invalid_policy": 80,
    "target_changed": 75,
    "denied": 70,
    "invalid_arguments": 60,
}


class SessionRisk:
    """Score audit events using the last five completed clicks in this session."""

    def __init__(self):
        self.clicks = deque(maxlen=5)

    def assess(self, name, reason, outcome, target):
        now = monotonic()
        while self.clicks and now - self.clicks[0] >= 10:
            self.clicks.popleft()

        base = 5 if name == "inspect_target" else 0
        recent = 0
        if name == "click":
            base = 40 if target == "windows_test_pad" else 25
            recent = len(self.clicks)
            if outcome == "completed":
                self.clicks.append(now)

        score = max(base + 10 * recent, MINIMUM_SCORE.get(reason, 0))
        return {"risk_score": score, "recent_clicks": recent}
