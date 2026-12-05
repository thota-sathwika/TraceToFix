"""Index a repository with SIE embeddings and search it with a bug report."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
from sie_sdk import SIEClient
from sie_sdk.types import Item

MODEL = "Snowflake/snowflake-arctic-embed-l-v2.0"
ALLOWED_SUFFIXES = {
    ".c", ".cc", ".cpp", ".cs", ".go", ".h", ".hpp", ".java", ".js",
    ".jsx", ".kt", ".md", ".php", ".py", ".rb", ".rs", ".scala", ".sh",
    ".sql", ".swift", ".toml", ".ts", ".tsx", ".yaml", ".yml",
}
SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "vendor",
    "dist", "build", "target", "coverage", ".next", ".cache", "__pycache__",
}
CHUNK_LINES = 80
OVERLAP_LINES = 10
MAX_FILE_BYTES = 1_000_000
EMBED_BATCH_SIZE = 32


def source_chunks(root: Path) -> tuple[list[dict[str, Any]], int, int]:
    """Read supported text files and make overlapping, line-addressable chunks."""
    chunks: list[dict[str, Any]] = []
    total_lines = 0
    file_count = 0
    root = root.resolve()

    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP_DIRS)
        for name in sorted(files):
            path = Path(current) / name
            if path.suffix.lower() not in ALLOWED_SUFFIXES:
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except (OSError, UnicodeError):
                continue

            file_count += 1
            total_lines += len(lines)
            step = CHUNK_LINES - OVERLAP_LINES
            for offset in range(0, len(lines), step):
                part = lines[offset : offset + CHUNK_LINES]
                if not any(line.strip() for line in part):
                    continue
                start_line = offset + 1
                chunks.append({
                    "path": path.relative_to(root).as_posix(),
                    "start_line": start_line,
                    "end_line": min(offset + len(part), len(lines)),
                    "text": "\n".join(part),
                })
                if offset + CHUNK_LINES >= len(lines):
                    break
    return chunks, file_count, total_lines


def make_client() -> SIEClient:
    if not os.environ.get("SIE_API_KEY"):
        raise SystemExit("SIE_API_KEY is missing. Set it in this PowerShell session first.")
    return SIEClient(api_key=os.environ["SIE_API_KEY"], base_url="https://api.superlinked.com")


def index_repository(root: Path, output: Path) -> None:
    if not root.is_dir():
        raise SystemExit(f"Repository folder not found: {root}")

    chunks, file_count, total_lines = source_chunks(root)
    if not chunks:
        raise SystemExit("No supported source files found in that folder.")

    client = make_client()
    try:
        for start in range(0, len(chunks), EMBED_BATCH_SIZE):
            batch = chunks[start : start + EMBED_BATCH_SIZE]
            items = [Item(id=str(start + i), text=chunk["text"]) for i, chunk in enumerate(batch)]
            vectors = client.encode(MODEL, items)
            for chunk, vector in zip(batch, vectors, strict=True):
                chunk["embedding"] = np.asarray(vector["dense"], dtype=np.float32).tolist()
            done = min(start + len(batch), len(chunks))
            print(f"Embedded {done}/{len(chunks)} chunks")
    finally:
        client.close()

    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "model": MODEL,
        "repository": str(root.resolve()),
        "source_files": file_count,
        "source_lines": total_lines,
        "chunks": chunks,
    }
    output.write_text(json.dumps(payload), encoding="utf-8")
    print(f"Indexed {file_count} files, {total_lines:,} lines, {len(chunks)} chunks")
    print(f"Local index saved to: {output.resolve()}")


def retrieve(query: str, index_path: Path, top_k: int = 5) -> list[dict[str, Any]]:
    if not index_path.is_file():
        raise SystemExit(f"Index not found: {index_path}. Run the index command first.")
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    chunks = payload.get("chunks", [])
    if not chunks:
        raise SystemExit("The saved index contains no chunks.")

    client = make_client()
    try:
        query_vector = np.asarray(
            client.encode(payload["model"], Item(text=query), is_query=True)["dense"],
            dtype=np.float32,
        )
    finally:
        client.close()

    query_norm = float(np.linalg.norm(query_vector))
    ranked: list[tuple[float, dict[str, Any]]] = []
    for chunk in chunks:
        vector = np.asarray(chunk["embedding"], dtype=np.float32)
        denom = query_norm * float(np.linalg.norm(vector))
        score = float(np.dot(query_vector, vector) / denom) if denom else 0.0
        ranked.append((score, chunk))

    ranked.sort(key=lambda result: result[0], reverse=True)
    return [
        {
            "score": score,
            "path": chunk["path"],
            "start_line": chunk["start_line"],
            "end_line": chunk["end_line"],
            "text": chunk["text"],
        }
        for score, chunk in ranked[: max(1, top_k)]
    ]


def search_index(query: str, index_path: Path, top_k: int) -> None:
    results = retrieve(query, index_path, top_k)
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    print(f"Repository: {payload['repository']}")
    for result in results:
        print(
            f"\n{result['score']:.3f}  "
            f"{result['path']}:{result['start_line']}-{result['end_line']}"
        )
        excerpt = result["text"]
        print(excerpt[:1000] + ("\n…" if len(excerpt) > 1000 else ""))


def main() -> None:
    parser = argparse.ArgumentParser(description="Search a code repository with SIE embeddings.")
    commands = parser.add_subparsers(dest="command", required=True)

    index_parser = commands.add_parser("index", help="Embed supported source files in a repository.")
    index_parser.add_argument("repository", type=Path, help="Path to a local repository.")
    index_parser.add_argument("--output", type=Path, default=Path(".cache/trace_index.json"))

    search_parser = commands.add_parser("search", help="Find chunks related to a bug report.")
    search_parser.add_argument("query", help="Bug report or error trace to search for.")
    search_parser.add_argument("--index", type=Path, default=Path(".cache/trace_index.json"))
    search_parser.add_argument("--top-k", type=int, default=5)

    args = parser.parse_args()
    if args.command == "index":
        index_repository(args.repository, args.output)
    else:
        search_index(args.query, args.index, args.top_k)


if __name__ == "__main__":
    main()
