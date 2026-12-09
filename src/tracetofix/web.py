"""Small local web interface for read-only TraceToFix investigations."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIR = Path(__file__).resolve().parents[1]
if str(SOURCE_DIR) not in sys.path:
    sys.path.insert(0, str(SOURCE_DIR))

from tracetofix.evidence import extract_evidence

AGENT_SCRIPT = Path(__file__).with_name("agent.py")
REPOSITORY = PROJECT_ROOT / "demo" / "django"
INDEX_PATH = PROJECT_ROOT / ".cache" / "trace_index.json"
MAX_ISSUE_LENGTH = 2_000
MAX_OUTPUT_LENGTH = 30_000

PAGE = (PROJECT_ROOT / "public" / "index.html").read_text(encoding="utf-8")


def _run_investigation(issue: str) -> dict[str, object]:
    command = [
        sys.executable,
        str(AGENT_SCRIPT),
        issue,
        "--repo", str(REPOSITORY),
        "--index", str(INDEX_PATH),
        "--read-only",
    ]
    try:
        completed = subprocess.run(
            command,
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=900,
            check=False,
            env=os.environ.copy(),
        )
        combined_output = (completed.stdout + "\n" + completed.stderr).strip()
        output, evidence = extract_evidence(combined_output)
        output = output[-MAX_OUTPUT_LENGTH:]
        return {
            "status": "complete" if completed.returncode == 0 else "error",
            "output": output,
            "evidence": evidence,
            "returncode": completed.returncode,
        }
    except subprocess.TimeoutExpired as error:
        tail = (error.stdout or "") + "\n" + (error.stderr or "")
        if isinstance(tail, bytes):
            tail = tail.decode("utf-8", errors="replace")
        output = tail[-MAX_OUTPUT_LENGTH:]
        return {"status": "error", "output": output + "\nInvestigation timed out after 15 minutes."}
    except Exception as error:  # Keep failures visible in the local UI.
        return {"status": "error", "output": f"{type(error).__name__}: {error}"}


class TraceToFixHandler(BaseHTTPRequestHandler):
    server_version = "TraceToFixLocal/1.0"

    def _send_json(self, status_code: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return
        self._send_json(404, {"error": "Not found."})

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/investigate":
            self._send_json(404, {"error": "Not found."})
            return
        if not self.headers.get("Content-Type", "").lower().startswith("application/json"):
            self._send_json(415, {"error": "Send issue text as application/json."})
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length < 1 or content_length > 8_192:
                raise ValueError("Request body must be between 1 and 8,192 bytes.")
            payload = json.loads(self.rfile.read(content_length))
            issue = payload.get("issue") if isinstance(payload, dict) else None
            if not isinstance(issue, str) or not issue.strip() or len(issue) > MAX_ISSUE_LENGTH:
                raise ValueError(f"Enter an issue between 1 and {MAX_ISSUE_LENGTH} characters.")
        except (ValueError, json.JSONDecodeError) as error:
            self._send_json(400, {"error": str(error)})
            return

        if not os.environ.get("SIE_API_KEY"):
            self._send_json(400, {"error": "SIE_API_KEY is not set in the PowerShell session that launched the web server."})
            return
        if not REPOSITORY.is_dir() or not INDEX_PATH.is_file():
            self._send_json(400, {"error": "The Django demo or SIE index is missing. Index demo/django first."})
            return

        result = _run_investigation(issue.strip())
        self._send_json(200 if result.get("status") == "complete" else 502, result)

    def log_message(self, format: str, *args: object) -> None:
        print(f"[web] {self.address_string()} - {format % args}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local TraceToFix web demo.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not (1 <= args.port <= 65_535):
        raise SystemExit("Port must be between 1 and 65535.")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), TraceToFixHandler)
    print(f"TraceToFix is running at http://127.0.0.1:{args.port}")
    print("This local demo is read-only. Press Ctrl+C to stop it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping TraceToFix web demo...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
