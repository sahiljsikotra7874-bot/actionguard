# ActionGuard

**v0.1.0 | Experimental Python MCP proxy**

ActionGuard checks tool calls against local policy and a session goal. Try a single approved click on a Windows test pad or run the checks against a simulated counter.

The prototype supports two tools, `inspect_target` and `click`. External MCP backends and system-wide desktop control are outside this release.

## Fresh installation on Windows

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
```

## Run the demos and tests

```powershell
.\.venv\Scripts\python.exe -m actionguard demo
.\.venv\Scripts\python.exe -m actionguard demo --policy policies/simulation.yaml
.\.venv\Scripts\python.exe -m pytest -q
```

The default policy denies the simulated click and ends at zero. The second demo permits a click and ends at one. Inspect `audit.jsonl` for decisions and risk scores.

## Windows MVP

Double-click Start-ActionGuard.cmd or run `.\.venv\Scripts\python.exe -m actionguard windows` from this folder. Keep the test pad visible and in front. Select Request click, then Deny or Allow once. Approval places a green mark at the center and increments the count. Closing the prompt denies the request. Leaving it open for 20 seconds expires it. Move the target or switch applications during approval to test cancellation.

Emergency stop, Stop inside the prompt, or Esc while either window has focus blocks subsequent requests until restart. It applies only to this instance. There is no global hotkey. A stop does not undo earlier marks.

For MCP use the same Python executable with arguments `-m actionguard windows-serve` and this project as working directory. Keep the test pad in front when the client calls inspect_target or click. This mode runs the local pad directly instead of forwarding to the headless mock. Policy policies/windows.yaml permits requests for review. An allowed click still requires approval. The headless demo and serve commands remain independent simulations.

Win32 checks the foreground root, owning PID and window at the requested screen point. Only the built-in 320 x 200 pad is supported. Focus is sampled during review and checked again at execution. Very brief changes can escape sampling. The popup is a workflow demo and cannot authenticate a human against other desktop automation. Mixed DPI and multiple monitors remain unverified.

For an MCP client, use the absolute virtual environment python.exe as command with arguments -m actionguard serve --policy followed by an absolute policy path. Set the working directory to a writable project folder. The server uses stdin/stdout and exits on disconnect.

## Threat model and compatibility

The client may request unknown tools or send misleading arguments. The proxy validates inputs, reloads local policy per request, gives deny priority, and checks the bundled backend catalog before forwarding. Only inspect_target with empty arguments and click with integer x from 0 to 319 and y from 0 to 199 are recognized. Unlisted actions are denied. A timeout after dispatch leaves the outcome unknown. Avoid automatic retries.

Trust assumptions include the Python environment, policy, bundled backend and working directory. The JSONL log omits raw arguments and unknown names. It has no rotation or tamper protection. Other processes and SDK diagnostics are outside this logging guarantee.

Tested with the Python MCP SDK over stdio for the mock and separately with the Windows test pad. No external desktop input, upstream openSkydive compatibility, rate limits or system-wide enforcement.


## Sensitive data protection

ActionGuard blocks supported credentials in tool arguments and in replies from
the simulated MCP backend. It checks nested data for non-empty strings in
credential fields such as password and api_key, and for common API token
formats and PEM private key headers. A match returns sensitive_data_detected
and records only the reason and outcome in the ActionGuard audit log.
A response_blocked event means the backend call already ran and its reply was
withheld. The Windows test pad applies the same argument check.

Coverage is limited to supported credential patterns and fields in these MCP
calls. Personal information, encoded credentials, files, and network traffic
outside these calls are outside the scope of this check.

## Dynamic risk scoring

Each audit event includes a heuristic risk_score from 0 to 100. Policy and
approval enforce permissions independently of this score. Inspection starts
at 5, simulated clicks at 25 and Windows pad clicks at 40. Each click adds
10 points per prior completed click in the last 10 seconds of this session,
up to five. recent_clicks records the count used for that event.
Non-click events use zero for this count. Stop events score zero.
A denial raises the score to at least 70, a catalog mismatch to 95 and a
credential match to 100. These weights are illustrative, not probabilities.

## MCP tool integrity monitor

Before each policy-allowed simulated call the proxy compares the full advertised
catalog with its local definitions. Tool order and JSON object key order are
ignored. Missing, extra or duplicate tools, pagination and changes to schemas,
descriptions, annotations or metadata block dispatch with schema_mismatch.
The error and audit event include integrity_changes with fixed categories only.
The next request checks again. The monitor covers advertised definitions.
Backend implementation and actual operating system permissions are outside
its scope. The Windows pad runs locally without an upstream catalog.

## Intent verification and action chain analysis

Set the session goal in the trusted launcher. The same options work with
demo, serve, windows and windows-serve. Existing policy and Windows approval
checks still apply. The default policy denies clicks, so the examples use
the simulation policy.

```powershell
.\.venv\Scripts\python.exe -m actionguard demo --policy policies/simulation.yaml --intent inspect-only
.\.venv\Scripts\python.exe -m actionguard demo --policy policies/simulation.yaml --intent click-once --point 12 8 --require-inspection
.\.venv\Scripts\python.exe -m actionguard windows --intent click-once --require-inspection
```

- The default intent, policy, follows the configured permissions. inspect-only
  rejects clicks. click-once allows at most one click dispatch per process.
  An optional --point X Y restricts that click to one pad coordinate.
  The agent cannot change these settings through tool arguments.
- --require-inspection requires a successful inspect_target within the previous
  30 seconds. Each click dispatch consumes that inspection. Windows also checks
  the pad identity and position. Use Inspect before Request click on the pad.
- A denied approval spends no click. A dispatched click with an uncertain
  outcome requires successful inspection before another click. Inspection
  never renews a spent click-once allowance. Restarting starts a new session.
- Audit reasons include intent_mismatch, intent_exhausted, inspection_required
  and outcome_unverified. These deterministic checks cover the two bundled
  tools. They do not interpret natural-language prompts or track document flows.

## Simulation architecture

```mermaid
flowchart TD
    Client[MCP client] --> Checks[Credential, policy and intent checks]
    Checks -->|Permitted| Catalog[Check tool catalog]
    Checks -->|Rejected| Block[Block and log]
    Catalog -->|Changed| Block
    Catalog -->|Matches| Backend[Simulated backend]
    Backend --> Filter[Scan reply for credentials]
    Filter -->|Detected| Block
    Filter -->|Clear| Reply[Return result and log outcome]
```

## Verification

The local Windows suite passed 78 tests. A separate Linux cloud run passed 9 session tests and 37 additional MCP calls across six simulated sessions. Windows approval tests use a mock UI.
