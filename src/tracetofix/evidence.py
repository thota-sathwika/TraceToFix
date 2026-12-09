"""Extract source and test evidence cards from read-only agent tool events."""

from __future__ import annotations

import json


def extract_evidence(output: str) -> tuple[str, list[dict[str, str]]]:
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
                matches = search_result.get("matches", []) if isinstance(search_result, dict) else []
                for match in matches:
                    if isinstance(match, dict):
                        evidence.append({
                            "kind": "Test keyword match",
                            "path": str(match.get("path", "")),
                            "lines": f"Line {match.get('line', '?')}",
                            "text": str(match.get("text", "")),
                        })
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
    return "\n".join(visible_lines), evidence[:24]
