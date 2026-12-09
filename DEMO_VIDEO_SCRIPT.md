# TraceToFix Demo Video Script

Record a 60–90 second walkthrough. The goal is to show SIE doing work in the app, not just show the model names in the README.

## Before recording

- Make sure the Django demo is cloned into `demo/django` and indexed at `.cache/trace_index.json`.
- In the same PowerShell session, set `SIE_API_KEY` without showing or recording the key.
- Start the local website and open `http://127.0.0.1:8000`.
- Close other tabs or windows that could show private information.

## Recording sequence

### 1. Introduce the project — 10 seconds

Say: “TraceToFix is an agentic debugging assistant. It uses Superlinked Inference Engine to search code and tests, inspect evidence, and explain what it found.”

### 2. Show the SIE integration — 10 seconds

Point to the integration panel on the page:

- `Snowflake/snowflake-arctic-embed-l-v2.0` embeds code and search queries for semantic retrieval.
- `Qwen/Qwen3.5-4B` makes tool-calling decisions and writes the report.

### 3. Run a real investigation — 30–45 seconds

Enter this question and click **Investigate issue**:

> Does Django flush the session when a different user logs in? Find the implementation and relevant test. Explain what the code and test prove. Do not run tests or propose a patch.

Show the SIE semantic-match evidence cards, the source and test file paths, and the final report. Briefly explain that the app reads source evidence and sends the issue plus retrieved excerpts to SIE for inference.

### 4. State the limits honestly — 10 seconds

Say: “This web demo is read-only. I did not run Django tests or change Django code in this investigation. The command-line version has separate approval gates for test and patch actions.”

### 5. Optionally show metered activity — 10 seconds

If you show the Superlinked Console, show only the Encode/Generate usage summary before and after the run. Never show API key values or credentials.

## Keep these claims accurate

- Do not say tests passed unless you actually ran them and captured the result.
- Do not say a patch was applied unless you approved it and verified the changed files.
- A new index build uses SIE embedding credits; opening the website does not.
- Hide API keys, passwords, account details, and any unrelated personal information from the recording.
