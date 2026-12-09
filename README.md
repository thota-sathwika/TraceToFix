# TraceToFix

**An evidence-first agent for investigating bugs in large codebases.**

**Try the live demo:** [trace-to-fix-gamma.vercel.app](https://trace-to-fix-gamma.vercel.app) · **Source code:** [github.com/thota-sathwika/TraceToFix](https://github.com/thota-sathwika/TraceToFix)

TraceToFix takes a bug report or error description, searches a code repository with Superlinked Inference Engine (SIE), inspects relevant source and tests, and explains what the evidence supports. Its command-line agent can also propose a patch and run an approved test command. A local web interface makes read-only investigations easier to follow.

> **Current status:** Working prototype demonstrated on Django. The web interface is read-only. Patch and test actions are available in the CLI and require explicit approval. The demo investigation described below did not run Django tests or change Django source.

## Problem and solution

When a bug report arrives, an engineer often has to search a large repository, identify related tests, and trace how the behavior works before making a change. TraceToFix uses semantic retrieval to narrow the search, then uses bounded tools to inspect candidate files and report its reasoning with paths and line numbers. If the evidence is incomplete, the agent should say so instead of inventing a fix.

## Features

- Index source and documentation files with SIE embeddings.
- Retrieve semantically relevant code chunks and rank them locally with cosine similarity.
- Search Python test files for focused keywords to find additional test evidence.
- Read bounded line ranges from files inside the selected repository.
- Show retrieved paths, line ranges, and snippets as evidence cards in the local website.
- In the CLI, propose a unified diff and run only the configured Django `auth_tests` suite, with user approval.
- Keep generated indexes, the Python virtual environment, and the Django demo checkout out of Git.

The website is read-only: it cannot run tests or apply patches. The CLI applies an approved patch to the selected target checkout after `git apply --check`; it does not create an isolated worktree yet. The local website uses the full Django checkout and index. The Vercel-hosted website uses a small bundled Django sample so the full local checkout and its 205 MB index do not need to be deployed.

## Superlinked SIE integration

SIE is used for both semantic code retrieval and the agent's tool-calling loop:

| SIE model | Operation | Where it is used | What it does |
| --- | --- | --- | --- |
| `Snowflake/snowflake-arctic-embed-l-v2.0` | `encode` | `src/tracetofix/retrieval.py` — `index_repository()` and `retrieve()` | Embeds repository chunks during indexing and the issue/search query during retrieval. The query vector is compared with the local vectors using cosine similarity. |
| `Qwen/Qwen3.5-4B` | `chat_completions` with tools | `src/tracetofix/agent.py` — `run_agent()` | Chooses when to search or read files and produces the final investigation report from retrieved evidence. |

The local website in `src/tracetofix/web.py` and the Vercel function in `api/investigate.py` start the agent in read-only mode. Opening either page does not call SIE; submitting an investigation does. The code performs actual SIE inference requests, not just a mention of the service.

## How it works

```mermaid
flowchart LR
    Repo[Local code repository] --> Indexer[TraceToFix indexer]
    Indexer --> SIEEmbed[SIE embedding API]
    SIEEmbed --> LocalIndex[Local JSON index]
    Issue[Bug report] --> Interface[Local website or CLI]
    Interface --> Agent[Python agent]
    Agent --> SIEChat[SIE tool-calling model]
    SIEChat --> Agent
    Agent --> LocalIndex
    Agent --> Repo
    Agent --> Report[Evidence-backed report]
    Agent -->|CLI with approval| Patch[Patch or test action]
```

**Data handling:** Indexing sends supported source chunks to SIE for embeddings and stores vectors plus source excerpts in `.cache/trace_index.json` locally. During an investigation, the issue and retrieved excerpts are sent to SIE for inference. The website binds to `127.0.0.1`, and the API key is read by the local server from `SIE_API_KEY`; it is not sent to the browser. Do not commit API keys or generated indexes.

## Demo walkthrough

The current example asks whether logging in as another user clears the previous authenticated session.

1. SIE indexed **8,892 Django source chunks**.
2. TraceToFix found the synchronous and asynchronous login paths in `django/contrib/auth/__init__.py`. The synchronous path calls `request.session.flush()` when the session belongs to a different user; the async path calls `aflush()`.
3. It found `test_session_key_flushed_on_login` in `tests/auth_tests/test_views.py`, which logs in as one user, logs in as `staff`, and asserts that the session key changed.
4. The session backend's `flush()` clears session data, deletes the old session, and resets the session key.

This is source and test inspection only. Django tests were **not run**, and no Django source was changed in this demo.

For a short recording plan that demonstrates the real SIE calls and results, see [DEMO_VIDEO_SCRIPT.md](DEMO_VIDEO_SCRIPT.md).

## Technology

| Component | Purpose |
| --- | --- |
| Python 3.12+ | Agent, indexer, and local web server |
| `sie-sdk` | SIE embeddings and tool-calling model requests |
| NumPy | Local cosine-similarity ranking |
| SIE embedding model | `Snowflake/snowflake-arctic-embed-l-v2.0` |
| SIE chat model | `Qwen/Qwen3.5-4B` |
| HTML, CSS, JavaScript | Local read-only web interface |
| Django | Sample repository for the demo |

## Project structure

```text
TraceToFix/
├── api/investigate.py # Read-only Vercel Function
├── pyproject.toml     # Explicit Vercel Python function entrypoint
├── public/index.html  # Browser interface
├── src/tracetofix/
│   ├── agent.py       # Tool-calling investigation loop and guarded CLI actions
│   ├── retrieval.py   # Repository chunking, SIE indexing, and local ranking
│   └── web.py         # Local read-only website and evidence cards
├── quickstart.py      # Minimal SIE connection example
├── scripts/package_vercel_demo.py # Build the small hosted demo index
├── DEMO_VIDEO_SCRIPT.md # Short submission recording checklist
├── requirements.txt  # Python dependency list
├── demo/django/       # Local Django checkout; excluded from Git
├── demo/vercel_sample/ # Small licensed Django sample for Vercel
└── .cache/            # Local embedding index; excluded from Git
```

## Getting started

### Requirements

- Windows with PowerShell (commands below), or adapt the Python commands for another operating system.
- Python 3.12 or newer.
- A Superlinked account, an SIE API key with inference access, and available credits.
- Git, for downloading the project and Django.

### 1. Clone TraceToFix and install dependencies

```powershell
git clone https://github.com/thota-sathwika/TraceToFix.git
cd TraceToFix
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Set your SIE key in PowerShell

Enter the key at the hidden prompt. Keep it out of source files, screenshots, and Git commits.

```powershell
$secureKey = Read-Host "SIE API key" -AsSecureString
$env:SIE_API_KEY = [System.Net.NetworkCredential]::new("", $secureKey).Password
```

The environment variable is available only in this PowerShell session and its child processes. Set it again if you open a new terminal.

### 3. Add the Django demo checkout

The Django source is intentionally excluded from this repository. Clone it locally:

```powershell
New-Item -ItemType Directory -Force .\demo | Out-Null
git clone --depth 1 https://github.com/django/django.git .\demo\django
```

### 4. Build the local SIE index

```powershell
.\.venv\Scripts\python.exe .\src\tracetofix\retrieval.py index .\demo\django
```

The indexer reads supported source and documentation files, chunks them into line-addressable sections, and requests embeddings from SIE. This uses SIE credits and may take time on the first run. The index is saved at `.cache/trace_index.json`.

### 5. Run the website

```powershell
.\.venv\Scripts\python.exe .\src\tracetofix\web.py
```

Open <http://127.0.0.1:8000>, enter an issue or choose an example, then select **Investigate issue**. The first inference request may take a minute. The page displays the agent trace and evidence cards. Press `Ctrl+C` in PowerShell to stop the local server.

## Deploy the read-only demo to Vercel

The hosted demo uses `demo/vercel_sample/`, a small subset of Django plus four precomputed SIE vectors. The live request embeds the user's query with `Snowflake/snowflake-arctic-embed-l-v2.0`, ranks those vectors locally, and uses `Qwen/Qwen3.5-4B` for up to five agent rounds. It does not bundle the full local index. The sample vectors are selected from the existing local index; packaging them makes no additional SIE embedding calls.

To regenerate the hosted sample, first clone Django and build the full local index using the steps above, then run:

```powershell
.\.venv\Scripts\python.exe .\scripts\package_vercel_demo.py
```

To deploy:

1. Commit and push the project to GitHub.
2. In Vercel, import `thota-sathwika/TraceToFix`. Choose **Other** as the framework preset, keep the repository root as the project root, and set the output directory to `public`.
3. In Vercel project settings, add a newly rotated `SIE_API_KEY` as a server-side environment variable for Preview and Production. Use a dedicated SIE key with inference permission and a low spend limit. Never put the key in the repository or browser code.
4. Deploy or redeploy. Vercel serves `public/index.html`; `api/investigate.py` handles `/api/investigate`. `vercel.json` sets the function's maximum duration to 300 seconds.

Each submitted investigation makes SIE inference calls and uses your SIE account credits. Opening the page alone does not call SIE. The issue and retrieved code excerpts are sent to SIE for inference. The hosted demo is read-only and uses the small bundled sample; full-repository indexing remains a local workflow.

## Command-line workflows

### Read-only investigation

```powershell
.\.venv\Scripts\python.exe .\src\tracetofix\agent.py "Check whether logging in as a different user clears the previous session. Find the implementation and relevant tests. Explain what the tests prove; do not run tests or propose a patch." --read-only
```

### Search the index directly

```powershell
.\.venv\Scripts\python.exe .\src\tracetofix\retrieval.py search "Login fails after the session token refreshes"
```

### Approval-gated actions

The CLI can propose a patch and run the Django `auth_tests` suite. Review any proposed diff. Type `APPLY` only if you want the patch applied to the target checkout. Type `RUN` only if you want the configured tests to execute. Press Enter at either prompt to cancel. The agent has no arbitrary shell tool.

## Evaluation plan

The prototype has one demonstrated Django investigation. To evaluate it for the Infer-a-Thon, the next measurements are:

1. Demonstrate one case where a patch is proposed and an approved test run produces visible output.
2. Demonstrate one case where the existing behavior is already correct.
3. Demonstrate one case where evidence is incomplete and the agent reports uncertainty.
4. Compare SIE retrieval with a keyword-search baseline using the same issues; record relevant-file recall and elapsed time.
5. Record tool-call traces and one example of a requested unsafe or unapproved action being blocked.

These cases and measurements are planned; they are not claimed as completed results.

## Acknowledgements

Built for the Infer-a-Thon Agentic Engineering track. Superlinked has permission to republish this project as an example.

## Author

Thota Sathwika · [@thota-sathwika](https://github.com/thota-sathwika)

## License

No license file has been added yet. Choose a license before granting others permission to reuse or redistribute this project.
