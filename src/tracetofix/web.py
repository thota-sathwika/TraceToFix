"""Small local web interface for read-only TraceToFix investigations."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[2]
AGENT_SCRIPT = Path(__file__).with_name("agent.py")
REPOSITORY = PROJECT_ROOT / "demo" / "django"
INDEX_PATH = PROJECT_ROOT / ".cache" / "trace_index.json"
MAX_ISSUE_LENGTH = 2_000
MAX_OUTPUT_LENGTH = 30_000

JOBS: dict[str, dict[str, object]] = {}
JOBS_LOCK = threading.Lock()
EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tracetofix")

PAGE = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#0b1020">
  <title>TraceToFix — Repository Investigator</title>
  <style>
    :root { color-scheme: dark; --bg:#090e1c; --panel:#111a2d; --line:#26344d; --muted:#9aa9c2; --text:#eef4ff; --blue:#8bb5ff; --green:#91e4c1; }
    * { box-sizing:border-box }
    body { margin:0; min-height:100vh; color:var(--text); background:radial-gradient(ellipse at 18% 0%,#182b4c 0,transparent 42%),var(--bg); font:15px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif; }
    .wrap { width:min(980px,calc(100% - 32px)); margin:0 auto; padding:28px 0 56px; }
    header { display:flex; align-items:center; justify-content:space-between; gap:20px; margin-bottom:76px; }
    .brand { display:flex; align-items:center; gap:12px; font-weight:700; letter-spacing:.01em; }
    .mark { display:grid; place-items:center; width:38px; height:38px; border:1px solid #476a9c; border-radius:12px; color:var(--blue); background:#142440; font-size:20px; }
    .badge { border:1px solid #304462; border-radius:99px; padding:6px 11px; color:#bfcee4; font-size:12px; }
    .hero { max-width:760px; margin:0 auto 28px; text-align:center; }
    .eyebrow { color:var(--green); font-size:12px; font-weight:700; letter-spacing:.16em; text-transform:uppercase; }
    h1 { margin:14px 0 12px; font-size:clamp(36px,7vw,62px); line-height:1.04; letter-spacing:-.045em; }
    .sub { margin:0 auto; max-width:640px; color:#b2bfd4; font-size:17px; }
    .card { border:1px solid var(--line); border-radius:20px; background:linear-gradient(160deg,rgba(21,32,53,.97),rgba(14,22,38,.97)); box-shadow:0 25px 90px #0005; }
    form { margin:30px auto 0; padding:22px; max-width:820px; text-align:left; }
    label { display:block; margin-bottom:10px; font-size:14px; font-weight:650; }
    textarea { display:block; width:100%; min-height:132px; resize:vertical; padding:15px; border:1px solid #334563; border-radius:12px; outline:none; color:var(--text); background:#0a1222; font:14px/1.6 ui-sans-serif,system-ui,sans-serif; }
    textarea:focus { border-color:#76a9ff; box-shadow:0 0 0 3px #4986e52c; }
    .examples { display:flex; flex-wrap:wrap; align-items:center; gap:8px; margin-top:12px; }
    .examples-label { color:var(--muted); font-size:12px; }
    button.prompt-chip { border:1px solid #334563; border-radius:99px; padding:7px 11px; color:#c8d8ef; background:#111d31; font-size:12px; font-weight:550; }
    button.prompt-chip:hover { border-color:#6f94c7; background:#172945; }
    .actions { display:flex; align-items:center; justify-content:space-between; gap:18px; margin-top:15px; }
    .hint { color:var(--muted); font-size:12px; }
    button { border:0; border-radius:11px; padding:12px 18px; color:#081322; background:linear-gradient(110deg,#a9caff,#83e2bf); font-weight:750; cursor:pointer; }
    button:disabled { cursor:wait; opacity:.65; }
    .notice { max-width:820px; margin:14px auto 0; color:#a7b6ce; font-size:12px; text-align:left; }
    .sie-details { display:grid; grid-template-columns:1fr 1fr; gap:12px; max-width:820px; margin:14px auto 0; }
    .sie-item { padding:13px 15px; border:1px solid #2a3b58; border-radius:12px; background:#101a2cdd; }
    .sie-label { display:block; margin-bottom:5px; color:var(--green); font-size:11px; font-weight:750; letter-spacing:.08em; text-transform:uppercase; }
    .sie-item code { color:#e0ebfa; font-size:12px; overflow-wrap:anywhere; }
    .sie-item p { margin:5px 0 0; color:var(--muted); font-size:12px; }
    .result { display:none; max-width:820px; margin:22px auto 0; overflow:hidden; }
    .result-head { display:flex; align-items:center; justify-content:space-between; padding:14px 18px; border-bottom:1px solid var(--line); color:#d9e5f7; font-size:13px; font-weight:700; }
    #status { color:var(--blue); font-weight:500; }
    #evidence-list { display:grid; gap:12px; padding:16px; }
    .evidence-item { overflow:hidden; border:1px solid #2a3b58; border-radius:12px; background:#0b1424; }
    .evidence-meta { display:flex; flex-wrap:wrap; justify-content:space-between; gap:6px 16px; padding:11px 13px; color:#aebed6; font-size:12px; }
    .evidence-title { color:#dce9fb; font-weight:700; }
    .evidence-snippet { max-height:190px; overflow:auto; margin:0; padding:12px 13px; border-top:1px solid #202e45; color:#a9bddb; white-space:pre-wrap; overflow-wrap:anywhere; font:12px/1.55 ui-monospace,SFMono-Regular,Consolas,monospace; }
    .empty-evidence { margin:0; padding:6px; color:var(--muted); font-size:13px; }
    pre { margin:0; max-height:560px; overflow:auto; padding:20px; color:#d5e2f5; white-space:pre-wrap; overflow-wrap:anywhere; font:13px/1.65 ui-monospace,SFMono-Regular,Consolas,monospace; }
    .spinner { display:inline-block; width:11px; height:11px; margin-right:7px; border:2px solid #4b6080; border-top-color:#a9caff; border-radius:50%; animation:spin .8s linear infinite; vertical-align:-1px; }
    @keyframes spin { to { transform:rotate(360deg) } }
    footer { margin:44px auto 0; color:#7f90ab; font-size:12px; text-align:center; }
    @media(max-width:600px) { header{margin-bottom:54px} .badge{display:none} form{padding:16px} .actions{align-items:flex-start; flex-direction:column} button{width:100%} .sie-details{grid-template-columns:1fr} }
  </style>
</head>
<body>
  <main class="wrap">
    <header><div class="brand"><span class="mark">⌕</span> TraceToFix</div><span class="badge">SIE-powered · read-only demo</span></header>
    <section class="hero">
      <div class="eyebrow">Repository investigator</div>
      <h1>From bug report<br>to code evidence.</h1>
      <p class="sub">Describe a behavior to investigate. TraceToFix searches Django’s code and tests, reads relevant files, and returns an evidence-backed report.</p>
    </section>
    <form class="card" id="form">
      <label for="issue">What should TraceToFix investigate?</label>
      <textarea id="issue" maxlength="2000" required placeholder="Describe the bug or behavior you want TraceToFix to investigate…"></textarea>
      <div class="examples" aria-label="Example questions">
        <span class="examples-label">Try an example:</span>
        <button class="prompt-chip" type="button" data-example="0">Session switching</button>
        <button class="prompt-chip" type="button" data-example="1">Logout behavior</button>
        <button class="prompt-chip" type="button" data-example="2">Password changes</button>
      </div>
      <div class="actions"><span class="hint">Repository: Django demo · The first SIE request may take a minute.</span><button id="submit" type="submit">Investigate issue&nbsp; →</button></div>
    </form>
    <section class="sie-details" aria-label="Superlinked model usage">
      <article class="sie-item"><span class="sie-label">SIE semantic search · encode</span><code>Snowflake/snowflake-arctic-embed-l-v2.0</code><p>Embeds code chunks and search queries to find related files.</p></article>
      <article class="sie-item"><span class="sie-label">SIE agent · tool calling</span><code>Qwen/Qwen3.5-4B</code><p>Chooses search and file-reading tools, then writes the evidence report.</p></article>
    </section>
    <p class="notice">Read-only demo: this page cannot run tests or apply code changes. Your issue and retrieved code excerpts are sent to the SIE API for inference; your API key stays in the local server environment.</p>
    <section class="card result" id="evidence-panel" aria-live="polite">
      <div class="result-head"><span>Evidence retrieved</span><span id="evidence-count"></span></div>
      <div id="evidence-list"></div>
    </section>
    <section class="card result" id="result" aria-live="polite">
      <div class="result-head"><span>Investigation trace</span><span id="status"></span></div>
      <pre id="output"></pre>
    </section>
    <footer>TraceToFix · Agentic Engineering · Runs locally on your computer</footer>
  </main>
  <script>
    const form = document.querySelector('#form');
    const button = document.querySelector('#submit');
    const result = document.querySelector('#result');
    const evidencePanel = document.querySelector('#evidence-panel');
    const evidenceList = document.querySelector('#evidence-list');
    const evidenceCount = document.querySelector('#evidence-count');
    const status = document.querySelector('#status');
    const output = document.querySelector('#output');
    const issueBox = document.querySelector('#issue');
    const examples = [
      "When a different user logs in, does Django clear the previous session? Find the implementation and relevant tests.",
      "When a user logs out, does Django clear their session? Find the code and tests that show what happens.",
      "After a user's password changes, what happens to their existing login session? Find the implementation and tests."
    ];
    document.querySelectorAll('[data-example]').forEach(chip => {
      chip.addEventListener('click', () => {
        issueBox.value = examples[Number(chip.dataset.example)] || '';
        issueBox.focus();
      });
    });
    const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
    function renderEvidence(items) {
      evidencePanel.style.display = 'block';
      evidenceList.replaceChildren();
      evidenceCount.textContent = items.length ? `${items.length} items` : 'No items';
      if (!items.length) {
        const empty = document.createElement('p');
        empty.className = 'empty-evidence';
        empty.textContent = 'No source excerpts were returned. See the investigation trace below.';
        evidenceList.append(empty);
        return;
      }
      for (const item of items) {
        const card = document.createElement('article');
        card.className = 'evidence-item';
        const meta = document.createElement('div');
        meta.className = 'evidence-meta';
        const title = document.createElement('span');
        title.className = 'evidence-title';
        title.textContent = item.kind || 'Repository evidence';
        const location = document.createElement('span');
        location.textContent = `${item.path || 'Unknown file'}${item.lines ? ' · ' + item.lines : ''}`;
        meta.append(title, location);
        const snippet = document.createElement('pre');
        snippet.className = 'evidence-snippet';
        snippet.textContent = item.text || '';
        card.append(meta, snippet);
        evidenceList.append(card);
      }
    }
    form.addEventListener('submit', async event => {
      event.preventDefault();
      button.disabled = true;
      result.style.display = 'block';
      output.textContent = '';
      status.innerHTML = '<span class="spinner"></span>Starting investigation…';
      try {
        const start = await fetch('/api/investigate', {
          method:'POST', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({issue:issueBox.value})
        });
        const job = await start.json();
        if (!start.ok) throw new Error(job.error || 'Could not start investigation.');
        status.innerHTML = '<span class="spinner"></span>Searching repository and reading evidence…';
        while (true) {
          await sleep(1200);
          const response = await fetch('/api/runs/' + encodeURIComponent(job.id));
          const state = await response.json();
          if (!response.ok) throw new Error(state.error || 'Could not read investigation status.');
          if (state.status === 'complete') {
            status.textContent = 'Complete';
            renderEvidence(state.evidence || []);
            output.textContent = state.output || 'No output returned.'; break;
          }
          if (state.status === 'error') {
            status.textContent = 'Could not complete';
            renderEvidence(state.evidence || []);
            output.textContent = state.output || state.error || 'Unknown error.'; break;
          }
        }
      } catch (error) {
        status.textContent = 'Error'; output.textContent = error.message;
      } finally { button.disabled = false; }
    });
  </script>
</body>
</html>"""


def _extract_evidence(output: str) -> tuple[str, list[dict[str, str]]]:
    visible_lines: list[str] = []
    evidence: list[dict[str, str]] = []
    for line in output.splitlines():
        if not line.startswith("TRACE_EVENT:"):
            visible_lines.append(line)
            continue
        try:
            event = json.loads(line[len("TRACE_EVENT:"):])
            tool = event.get("tool", "")
            arguments = event.get("arguments") or {}
            result = event.get("result", "")
            if tool == "read_source_file":
                evidence.append({
                    "kind": "Source file read",
                    "path": str(arguments.get("path", "")),
                    "lines": f"Lines {arguments.get('start_line', '?')}–{arguments.get('end_line', '?')}",
                    "text": str(result),
                })
            elif tool == "search_repository":
                matches = json.loads(result)
                if isinstance(matches, list):
                    for match in matches:
                        if isinstance(match, dict):
                            evidence.append({
                                "kind": "SIE semantic match",
                                "path": str(match.get("path", "")),
                                "lines": f"Lines {match.get('start_line', '?')}–{match.get('end_line', '?')} · score {match.get('score', '?')}",
                                "text": str(match.get("text", "")),
                            })
            elif tool == "search_test_text":
                search_result = json.loads(result)
                for match in search_result.get("matches", []) if isinstance(search_result, dict) else []:
                    if isinstance(match, dict):
                        evidence.append({
                            "kind": "Test keyword match",
                            "path": str(match.get("path", "")),
                            "lines": f"Line {match.get('line', '?')}",
                            "text": str(match.get("text", "")),
                        })
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
    return "\n".join(visible_lines)[-MAX_OUTPUT_LENGTH:], evidence[:24]


def _run_investigation(job_id: str, issue: str) -> None:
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
        output, evidence = _extract_evidence(combined_output)
        with JOBS_LOCK:
            JOBS[job_id] = {
                "status": "complete" if completed.returncode == 0 else "error",
                "output": output,
                "evidence": evidence,
                "returncode": completed.returncode,
            }
    except subprocess.TimeoutExpired as error:
        tail = (error.stdout or b"") + b"\n" + (error.stderr or b"")
        output = tail.decode("utf-8", errors="replace")[-MAX_OUTPUT_LENGTH:]
        with JOBS_LOCK:
            JOBS[job_id] = {"status": "error", "output": output + "\nInvestigation timed out after 15 minutes."}
    except Exception as error:  # Keep failures visible in the local UI.
        with JOBS_LOCK:
            JOBS[job_id] = {"status": "error", "output": f"{type(error).__name__}: {error}"}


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
        if path.startswith("/api/runs/"):
            job_id = path.rsplit("/", 1)[-1]
            with JOBS_LOCK:
                job = JOBS.get(job_id)
            if job is None:
                self._send_json(404, {"error": "Investigation not found."})
            else:
                self._send_json(200, {"id": job_id, **job})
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

        job_id = uuid.uuid4().hex
        with JOBS_LOCK:
            JOBS[job_id] = {"status": "running", "output": ""}
        EXECUTOR.submit(_run_investigation, job_id, issue.strip())
        self._send_json(202, {"id": job_id, "status": "running"})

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
        EXECUTOR.shutdown(wait=False, cancel_futures=True)


if __name__ == "__main__":
    main()
