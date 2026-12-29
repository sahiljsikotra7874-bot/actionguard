"""Detect supported credentials in MCP request and response data."""

import re


CREDENTIAL_FIELDS = frozenset({
    "api_key", "access_token", "client_secret", "password", "private_key",
})

CREDENTIAL_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])(?:"
    r"sk-(?:(?:proj|svcacct)-)?[A-Za-z0-9_-]{20,}"
    r"|gh[pousr]_[A-Za-z0-9]{36}"
    r"|github_pat_[A-Za-z0-9_]{22,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}"
    r")(?![A-Za-z0-9_-])"
    r"|-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"
)


def contains_credentials(payload: object) -> bool:
    pending = [payload]
    while pending:
        value = pending.pop()
        if isinstance(value, str) and CREDENTIAL_PATTERN.search(value):
            return True
        if isinstance(value, dict):
            for key, item in value.items():
                if (
                    isinstance(key, str)
                    and key.casefold().replace("-", "_") in CREDENTIAL_FIELDS
                    and isinstance(item, str)
                    and item.strip()
                ):
                    return True
                pending.extend((key, item))
        elif isinstance(value, list):
            pending.extend(value)
    return False
