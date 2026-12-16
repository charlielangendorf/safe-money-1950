#!/usr/bin/env python3
"""
Fail if anything that could be household-level data is about to be published.

    python analysis/check_no_microdata.py

Checks every file under docs/ and, if this is a git repository, the list of files git
would commit. Exit code 0 = clean, 1 = problems found.
"""

from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
MAX_RECORDS = 500
# The ICPSR file name; the DOI "ICPSR03612" used in citations is fine.
RAW_NAME = re.compile(r"03612-\d{4}-Data|Data-card_image", re.I)
RAW_CARD = re.compile(r"(?<![0-9])59[1-9YZ][0-9][0-9&\- ]{76}(?![0-9&\-])")
ID_FIELD = re.compile(r"^(id|ids|(interview|respondent|resp|household|hh|case|su|spending_?unit)"
                      r"[_ ]?(id|no|num|number|key)|caseid|sample_?book|cluster_?id)$", re.I)
# An interview number paired with a dollar amount, such as "0000": 12345
ID_VALUE = re.compile(r"""["'][0-9]{4}["']\s*:\s*[0-9][0-9_,]{4,}""")
PRIVATE = re.compile(r"^analysis/(raw|output)/|Analysis_Results\.txt$|card_image", re.I)


def walk(node, where, problems):
    if isinstance(node, list):
        if len(node) > MAX_RECORDS:
            problems.append(f"{where}: array with {len(node)} records (limit {MAX_RECORDS})")
        for i, item in enumerate(node):
            walk(item, f"{where}[{i}]", problems)
    elif isinstance(node, dict):
        if len(node) > MAX_RECORDS:
            problems.append(f"{where}: object with {len(node)} keys (limit {MAX_RECORDS})")
        for key, item in node.items():
            if ID_FIELD.match(key):
                problems.append(f"{where}: field named like an identifier: {key!r}")
            walk(item, f"{where}.{key}", problems)


def check_file(path: Path) -> list[str]:
    name, problems = str(path.relative_to(ROOT)), []
    if RAW_NAME.search(path.name):
        problems.append(f"{name}: file is named like the raw data")
    data = path.read_bytes()
    text = data.decode("latin-1")
    if RAW_CARD.search(text):
        problems.append(f"{name}: contains a line that looks like a raw data card")
    if RAW_NAME.search(text):
        problems.append(f"{name}: mentions the raw data file name")
    suffix = path.suffix.lower()
    if suffix == ".json":
        walk(json.loads(data.decode("utf-8")), name, problems)
    elif suffix in {".csv", ".tsv"}:
        rows = list(csv.reader(io.StringIO(text), delimiter="\t" if suffix == ".tsv" else ","))
        if len(rows) > MAX_RECORDS:
            problems.append(f"{name}: {len(rows)} rows (limit {MAX_RECORDS})")
        problems += [f"{name}: column named like an identifier: {c!r}" for c in (rows[0] if rows else [])
                     if ID_FIELD.match(c.strip())]
    elif suffix in {".zip", ".gz", ".parquet", ".pkl", ".xlsx", ".sav", ".dta", ".db", ".sqlite"}:
        problems.append(f"{name}: data or archive file type that this check cannot read")
    return problems


def git_files() -> list[str]:
    """Tracked files plus untracked files that are not ignored."""
    run = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
                         capture_output=True, text=True)
    return run.stdout.splitlines() if run.returncode == 0 else []


def main() -> int:
    files = [p for p in sorted(DOCS.rglob("*")) if p.is_file()]
    problems = [msg for p in files for msg in check_file(p)]
    repo = git_files()
    problems += [f"{f}: private file is not gitignored" for f in repo if PRIVATE.search(f)]
    for f in repo:  # raw cards pasted anywhere else in the repository
        p = ROOT / f
        if not p.is_file() or DOCS in p.parents:
            continue
        text = p.read_bytes().decode("latin-1")
        if RAW_CARD.search(text):
            problems.append(f"{f}: contains a line that looks like a raw data card")
        if ID_VALUE.search(text.replace('"0000": 12345', "")):
            problems.append(f"{f}: pairs an interview number with a value")
    if problems:
        print("FAIL: possible household-level data")
        print("\n".join("  " + p for p in problems))
        return 1
    print(f"OK: {len(files)} files in docs/ and {len(repo)} repository files contain no household-level data.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
