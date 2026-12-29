"""Read-only localhost monitor for the MVP."""
from collections import deque
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

HOST = "127.0.0.1:8000"


def page():
    rows = []
    log = Path("audit.jsonl")
    if log.exists():
        with log.open(encoding="utf8", errors="replace") as stream:
            for line in reversed(deque(stream, 20)):
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                cells = [str(entry.get("time", ""))[:19].replace("T", " ")]
                cells.extend(str(entry.get(key, "")) for key in ("target", "tool", "reason", "outcome"))
                rows.append("<tr>" + "".join("<td>" + escape(v) + "</td>" for v in cells) + "</tr>")
    return """<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1">
<meta http-equiv=refresh content=5><title>ActionGuard | Local audit</title>
<style>
body{margin:5vw auto;padding:0 5vw;max-width:1020px;background:#f4f7fa;color:#11283c;font:15px 'Segoe UI',sans-serif}
header{display:flex;align-items:center;justify-content:space-between;font-size:21px;font-weight:700}
span{color:#007664;font-size:13px}h1{margin:44px 0 6px}p{color:#53687a;margin:0 0 24px}
div{overflow:auto;background:white;border:1px solid #dce4ea;border-radius:14px}
table{width:100%;border-collapse:collapse;text-align:left;white-space:nowrap}
td,th{padding:12px 18px;border-bottom:1px solid #edf1f5}th{background:#11283c;color:white}
td:last-child{font-weight:600}footer{margin:20px 0;color:#53687a}
</style><header>ActionGuard <span>● Local monitor</span></header>
<h1>Recent activity</h1><p>Latest 20 audit events · Updates every 5 seconds</p>
<div><table><thead><tr><th>Time (UTC)</th><th>Target</th><th>Tool</th><th>Reason</th><th>Outcome</th></tr></thead><tbody>""" + (
        "".join(rows) or '<tr><td colspan="5">No events yet</td></tr>'
    ) + """</tbody></table></div><footer>Read-only view. Open Start-ActionGuard.cmd for the test pad, approvals and emergency stop.</footer></html>"""


class Monitor(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") not in (HOST, "localhost:8000") or self.path != "/":
            return self.send_error(404)
        data = page().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8000), Monitor).serve_forever()
