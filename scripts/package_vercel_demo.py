"""Package a small pre-embedded Django sample for the live Vercel demo.

Reads the existing local SIE index, keeps four relevant chunks, and copies the
matching Django source files plus their BSD license. It makes no SIE requests.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "demo" / "django"
DEFAULT_INDEX = ROOT / ".cache" / "trace_index.json"
DEFAULT_OUTPUT = ROOT / "demo" / "vercel_sample"
BUNDLED_REPOSITORY_MARKER = "__TRACE_TO_FIX_BUNDLED_DEMO__"

SELECTED_CHUNKS = {
    ("django/contrib/auth/__init__.py", 141),
    ("django/contrib/auth/__init__.py", 211),
    ("django/contrib/sessions/backends/base.py", 351),
    ("tests/auth_tests/test_views.py", 841),
}
SOURCE_FILES = sorted({path for path, _ in SELECTED_CHUNKS})


def package(source: Path, source_index: Path, destination: Path) -> None:
    if not source.is_dir():
        raise SystemExit(f"Django checkout not found: {source}")
    if not source_index.is_file():
        raise SystemExit(f"SIE index not found: {source_index}")

    payload = json.loads(source_index.read_text(encoding="utf-8"))
    chunks = [
        chunk for chunk in payload.get("chunks", [])
        if (chunk.get("path"), chunk.get("start_line")) in SELECTED_CHUNKS
    ]
    found = {(chunk["path"], chunk["start_line"]) for chunk in chunks}
    missing = SELECTED_CHUNKS - found
    if missing:
        raise SystemExit(f"The local index is missing selected chunks: {sorted(missing)}")

    destination.mkdir(parents=True, exist_ok=True)
    for relative in SOURCE_FILES:
        source_file = source / Path(relative)
        if not source_file.is_file():
            raise SystemExit(f"Indexed source file not found: {source_file}")
        target = destination / Path(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file, target)

    license_path = source / "LICENSE"
    if not license_path.is_file():
        raise SystemExit(f"Django license file not found: {license_path}")
    shutil.copy2(license_path, destination / "DJANGO-LICENSE.txt")

    compact_index = {
        "schema_version": payload.get("schema_version", 1),
        "model": payload["model"],
        "repository": BUNDLED_REPOSITORY_MARKER,
        "source_files": len(SOURCE_FILES),
        "source_lines": sum(len((source / Path(path)).read_text(encoding="utf-8").splitlines()) for path in SOURCE_FILES),
        "chunks": chunks,
    }
    (destination / "trace_index.json").write_text(
        json.dumps(compact_index, separators=(",", ":")), encoding="utf-8"
    )

    notice = """# Bundled Django demo sample

This folder contains four SIE-embedded source chunks and the matching source files used by the hosted TraceToFix demo. The files are copied from the Django project; see `DJANGO-LICENSE.txt` for its BSD license and redistribution terms.

The full Django checkout and its full embedding index are not included. The larger local demo remains available by cloning Django into `demo/django` and indexing it with TraceToFix.
"""
    (destination / "README.md").write_text(notice, encoding="utf-8")
    print(f"Packaged {len(chunks)} chunks from {len(SOURCE_FILES)} Django files into {destination}")
    print(f"Compact index size: {(destination / 'trace_index.json').stat().st_size:,} bytes")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    package(args.source, args.index, args.output)


if __name__ == "__main__":
    main()
