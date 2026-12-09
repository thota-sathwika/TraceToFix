"""Read-only, synchronous investigation endpoint for Vercel Functions."""

from __future__ import annotations

import io
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = PROJECT_ROOT / "src"
if str(SOURCE_DIR) not in sys.path:
    sys.path.insert(0, str(SOURCE_DIR))

from tracetofix.agent import run_agent
from tracetofix.evidence import extract_evidence

DEMO_REPOSITORY = PROJECT_ROOT / "demo" / "vercel_sample"
DEMO_INDEX = DEMO_REPOSITORY / "trace_index.json"
MAX_ISSUE_LENGTH = 2_000
MAX_BODY_LENGTH = 8_192
MAX_AGENT_ROUNDS = 5
MAX_OUTPUT_LENGTH = 30_000


class handler(BaseHTTPRequestHandler):
    server_version = "TraceToFixVercel/1.0"

    def _send_json(self, status_code: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/investigate":
            self._send_json(404, {"error": "Not found."})
            return
        if not self.headers.get("Content-Type", "").lower().startswith("application/json"):
            self._send_json(415, {"error": "Send issue text as application/json."})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length < 1 or content_length > MAX_BODY_LENGTH:
                raise ValueError(f"Request body must be between 1 and {MAX_BODY_LENGTH} bytes.")
            payload = json.loads(self.rfile.read(content_length))
            issue = payload.get("issue") if isinstance(payload, dict) else None
            if not isinstance(issue, str) or not issue.strip() or len(issue) > MAX_ISSUE_LENGTH:
                raise ValueError(f"Enter an issue between 1 and {MAX_ISSUE_LENGTH} characters.")
        except (ValueError, json.JSONDecodeError) as error:
            self._send_json(400, {"error": str(error)})
            return

        if not os.environ.get("SIE_API_KEY"):
            self._send_json(503, {"error": "SIE_API_KEY is missing from this Vercel project's environment variables."})
            return
        if not DEMO_REPOSITORY.is_dir() or not DEMO_INDEX.is_file():
            self._send_json(503, {"error": "The bundled read-only demo data is missing from this deployment."})
            return

        output_stream = io.StringIO()
        try:
            run_agent(
                DEMO_REPOSITORY,
                DEMO_INDEX,
                issue.strip(),
                read_only=True,
                allow_bundled_index=True,
                max_rounds=MAX_AGENT_ROUNDS,
                output_stream=output_stream,
            )
            output, evidence = extract_evidence(output_stream.getvalue())
            self._send_json(200, {
                "status": "complete",
                "output": output[-MAX_OUTPUT_LENGTH:],
                "evidence": evidence,
            })
        except (Exception, SystemExit) as error:
            detail, evidence = extract_evidence(output_stream.getvalue())
            self._send_json(502, {
                "status": "error",
                "error": f"{type(error).__name__}: {error}",
                "output": detail[-MAX_OUTPUT_LENGTH:],
                "evidence": evidence,
            })

    def do_GET(self) -> None:
        self._send_json(405, {"error": "Use POST /api/investigate."})

    def log_message(self, format: str, *args: object) -> None:
        print(f"[api] {self.address_string()} - {format % args}")
