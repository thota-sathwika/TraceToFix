Workflow: An engineer investigates a bug report, searches a large repository, reviews a proposed code change, and runs checks.
Input: A natural-language issue or error trace plus a repository of 50,000+ lines and its check command.
Action: Retrieve relevant code with SIE, inspect files, propose a patch, and run approved checks in the target checkout.
Proof: Show retrieved files, tool-call logs, actual check output, three end-to-end cases, a measured comparison, and one blocked unsafe action or uncertainty case.

# TraceToFix

**From error trace to verified fix.**

TraceToFix is an Agentic Engineering project for the Infer-a-Thon. It takes a bug report and a real code repository, finds likely relevant code with Superlinked Inference Engine (SIE), proposes a focused change through tools, and checks the result with the repository's own verification command.

Superlinked has permission to republish this project as an example.

## First milestone

Verify SIE access using `quickstart.py`. The script reads `SIE_API_KEY` from the environment; never place the key in source code or commit it.

## SIE code retrieval prototype

`src/tracetofix/retrieval.py` indexes supported source and documentation files with SIE embeddings, saves the vectors under TraceToFix's `.cache/` folder, and ranks chunks for a bug report using cosine similarity. It skips common generated and dependency folders and never writes to the target repository.

From this folder, index a real repository:

```powershell
.\.venv\Scripts\python.exe .\src\tracetofix\retrieval.py index "C:\path\to\your\repository"
```

Search it with a bug report:

```powershell
.\.venv\Scripts\python.exe .\src\tracetofix\retrieval.py search "Login fails after the session token refreshes"
```

The default index is `.cache/trace_index.json`. Keep it local; it contains source excerpts and embeddings from the indexed repository.

## Run the guarded agent

The agent uses SIE's tool-calling chat model to search the index, read bounded file excerpts, propose a unified diff, and run only the Django `auth_tests` suite. Test runs require typing `RUN`; a patch is applied only after it passes `git apply --check` and you type `APPLY`. It has no arbitrary shell tool.

Example investigation:

```powershell
.\.venv\Scripts\python.exe .\src\tracetofix\agent.py "Check that logging in as a different user flushes the previous authenticated session. Find the implementation and tests; propose a minimal patch only if the behavior is missing."
```

The default target is `demo/django`, and the default index is `.cache/trace_index.json`.

## Open the local website demo

The website is a local, read-only interface for running an investigation. It uses the same SIE index and Django demo as the command-line agent. After each run, it displays evidence cards with retrieved file paths, line ranges, and snippets. The browser cannot run tests or apply patches; use the CLI for approval-based patch and test workflows.

In PowerShell, from the TraceToFix folder, start the local server:

```powershell
.\.venv\Scripts\python.exe .\src\tracetofix\web.py
```

Open `http://127.0.0.1:8000` in your browser. Keep the server's PowerShell window open while using the page; press `Ctrl+C` there to stop it. The server binds only to your own computer. Make sure `SIE_API_KEY` is set in that same PowerShell session before starting the server. The issue and retrieved code excerpts are sent to the SIE API for inference; the API key is read by the local server and is not sent to the browser.

## Current demo result

The current demo investigates whether logging in as another user clears the previous authenticated session:

- SIE indexed 8,892 Django source chunks.
- TraceToFix found the synchronous and asynchronous login implementation in `django/contrib/auth/__init__.py`, which flushes a session when it belongs to a different user.
- It found `test_user_switch_forces_new_login` and its async counterpart in `tests/auth_tests/test_remote_user.py`. Each authenticates as `knownuser`, changes the `REMOTE_USER` header, and checks that the current user is no longer `knownuser`.
- Those tests demonstrate a user identity switch, but do not directly assert that old session-only data was deleted.
- No Django tests were run and no Django files were changed during this investigation.

This case demonstrates retrieval, file inspection, and evidence-based reporting. It does not yet demonstrate a patch being applied or a test run.

## Next demo milestones

1. Capture this run as a short terminal recording or screenshots, including the question, tool calls, and final evidence report.
2. Demonstrate one case where the agent proposes a patch, review the diff, and approve a relevant test run.
3. Demonstrate one case where the evidence is incomplete and the agent reports uncertainty without guessing.
4. Compare SIE retrieval with a simple keyword-search baseline and record retrieval quality and time.
5. Add a license before publishing the repository.

## License

Choose MIT or Apache-2.0 before publishing. Do not publish until the license is added and the repository contents are ready for public release.
