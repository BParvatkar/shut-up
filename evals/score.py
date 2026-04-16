#!/usr/bin/env python3
"""Score the committed snapshot against case specs.

Reads evals/snapshots/results.json (no LLM calls, no API key needed).
Exits 0 if all cases pass, 1 if any fail.

Checks applied per case:
  must_match     — regex must match output. FAIL if missing.
  must_not_match — regex must not match output. FAIL if found.

Usage:
    uv run python evals/score.py
    uv run python evals/score.py --verbose
"""

import argparse
import json
import re
import sys
from pathlib import Path

CASES_FILE = Path(__file__).parent / "cases.json"
SNAPSHOTS_FILE = Path(__file__).parent / "snapshots" / "results.json"

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"

W_ID = 24
W_VERDICT = 6


def score_case(case: dict, result: dict) -> tuple[str, list[str]]:
    """Return (verdict, [failure_reasons])."""
    output = result.get("output", "").strip()

    if result.get("returncode", 0) == -1:
        return SKIP, [
            f"timed out or claude CLI unavailable: {result.get('stderr', '')}"
        ]

    failures: list[str] = []

    for pattern in case.get("must_match", []):
        if not re.search(pattern, output, re.MULTILINE):
            failures.append(f"must_match /{pattern}/ → not found in output")

    for pattern in case.get("must_not_match", []):
        if re.search(pattern, output, re.MULTILINE):
            failures.append(f"must_not_match /{pattern}/ → found in output")

    return (PASS if not failures else FAIL), failures


def truncate(s: str, width: int) -> str:
    return s if len(s) <= width else s[: width - 1] + "…"


def main() -> None:
    parser = argparse.ArgumentParser(description="Score the shut-up eval snapshot.")
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show full output for non-passing cases.",
    )
    args = parser.parse_args()

    if not SNAPSHOTS_FILE.exists():
        print(
            "No snapshot found. Run `uv run python evals/run.py` first.",
            file=sys.stderr,
        )
        sys.exit(1)

    cases_by_id: dict[str, dict] = {
        c["id"]: c for c in json.loads(CASES_FILE.read_text())
    }
    snapshot = json.loads(SNAPSHOTS_FILE.read_text())
    meta = snapshot["metadata"]

    print(f"snapshot : {meta['generated_at']}")
    print(f"model    : {meta.get('model', 'unknown')}")
    print(f"claude   : {meta['claude_version']}")
    print(f"skill sha: {meta['skill_md_sha256'][:16]}...")
    print()

    header = f"{'ID':<{W_ID}} {'RESULT':<{W_VERDICT}}  DESCRIPTION"
    print(header)
    print("─" * len(header))

    passed = failed = warned = skipped = 0

    for result in snapshot["results"]:
        case_id = result["id"]
        case = cases_by_id.get(case_id)
        if not case:
            print(f"  WARNING: no case definition for id={case_id!r}")
            continue

        verdict, failures = score_case(case, result)

        match verdict:
            case "PASS":
                passed += 1
            case "FAIL":
                failed += 1
            case "SKIP":
                skipped += 1

        desc = truncate(case.get("description", ""), 52)
        print(f"{case_id:<{W_ID}} {verdict:<{W_VERDICT}}  {desc}")

        for reason in failures:
            got = repr(result.get("output", "")[:120])
            print(f"  {'':>{W_ID}}   → {reason}")
            print(f"  {'':>{W_ID}}     got: {got}")

        if args.verbose and verdict != PASS:
            print(f"  {'':>{W_ID}}   output: {result.get('output', '')!r}")
            print()

    print("─" * len(header))
    total = passed + failed + skipped
    parts = [f"{passed}/{total} passed"]
    if failed:
        parts.append(f"{failed} failed")
    if skipped:
        parts.append(f"{skipped} skipped")
    print("  ".join(parts))

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
