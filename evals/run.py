#!/usr/bin/env python3
"""Run shut-up eval cases via the claude CLI and save a snapshot.

The CLI intercepts `/shut-up` as a slash command before Claude sees the
message, so we never send the prefix directly. Instead, run.py builds a
system prompt that combines SKILL.md with an explicit mode-activation line,
then sends just the task as the user message.

Always uses --output-format stream-json so intermediate text emitted between
tool calls is captured, letting us verify narration is fully suppressed.

Usage:
    uv run python evals/run.py
    uv run python evals/run.py --dry-run
    uv run python evals/run.py --case all-create-file
    uv run python evals/run.py --model claude-haiku-4-5-20251001
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).parent.parent
SKILL_MD = ROOT / "shut-up" / "SKILL.md"
CASES_FILE = Path(__file__).parent / "cases.json"
SNAPSHOTS_DIR = Path(__file__).parent / "snapshots"
SANDBOX_DIR = Path(__file__).parent / "sandbox"
TIMEOUT = 120  # seconds per case
DEFAULT_MODEL = "claude-sonnet-4-5"


def get_claude_version() -> str:
    try:
        result = subprocess.run(
            ["claude", "--version"], capture_output=True, text=True, timeout=10
        )
        return result.stdout.strip() or result.stderr.strip()
    except Exception:
        return "unknown"


def build_system_prompt(skill_content: str) -> str:
    """Combine SKILL.md with an activation line so Claude knows the skill is live."""
    return f"{skill_content}\n\n---\nThe user has invoked: /shut-up\nApply the rules above."


def parse_stream_json(raw: str) -> tuple[str, str]:
    """Parse --output-format stream-json output.

    Returns (output, stream_text) where:
      output      — text from the final assistant message only
      stream_text — all text emitted across every assistant message (includes
                    intermediate narration between tool calls)

    Falls back to treating raw as plain text if no JSON lines parse cleanly.
    """
    all_chunks: list[str] = []
    message_texts: list[str] = []
    current_message: list[str] = []

    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue

        event_type = obj.get("type", "")

        # Full assistant message block (common in claude CLI stream-json)
        if event_type == "assistant":
            msg = obj.get("message", {})
            for block in msg.get("content", []):
                if block.get("type") == "text":
                    text = block.get("text", "").strip()
                    if text:
                        current_message.append(text)
            if current_message:
                message_texts.append("\n".join(current_message))
                all_chunks.extend(current_message)
                current_message = []

        # Streaming deltas
        elif event_type == "content_block_delta":
            delta = obj.get("delta", {})
            if delta.get("type") == "text_delta":
                text = delta.get("text", "")
                if text:
                    current_message.append(text)

        # End of a content block — flush current message buffer
        elif event_type == "content_block_stop" and current_message:
            joined = "".join(current_message).strip()
            if joined:
                message_texts.append(joined)
                all_chunks.append(joined)
            current_message = []

        # Result event used by some CLI versions
        elif event_type == "result":
            text = obj.get("result", "").strip()
            if text:
                message_texts.append(text)
                all_chunks.append(text)

    # Flush anything remaining
    if current_message:
        joined = "".join(current_message).strip()
        if joined:
            message_texts.append(joined)
            all_chunks.append(joined)

    if not message_texts:
        # Fallback: treat raw output as plain text
        stripped = raw.strip()
        return stripped, stripped

    output = message_texts[-1]  # final assistant message
    stream_text = "\n".join(all_chunks)  # everything across all messages
    return output, stream_text


def run_case(task: str, system_prompt: str | None, model: str) -> dict[str, str | int]:
    cmd = [
        "claude",
        "-p",
        task,
        "--model",
        model,
        "--output-format",
        "stream-json",
        "--verbose",
        "--allowedTools",
        "Read,Write,Edit,Bash,LS,Glob,Grep",
    ]
    if system_prompt:
        cmd = [
            "claude",
            "--system-prompt",
            system_prompt,
            "-p",
            task,
            "--model",
            model,
            "--output-format",
            "stream-json",
            "--verbose",
            "--allowedTools",
            "Read,Write,Edit,Bash,LS,Glob,Grep",
        ]

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=TIMEOUT, cwd=SANDBOX_DIR
        )
        output, stream_text = parse_stream_json(result.stdout)
        return {
            "output": output,
            "stream_text": stream_text,
            "stderr": result.stderr.strip(),
            "returncode": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {
            "output": "",
            "stream_text": "",
            "stderr": f"TIMEOUT after {TIMEOUT}s",
            "returncode": -1,
        }
    except FileNotFoundError:
        print(
            "ERROR: 'claude' CLI not found. Install Claude Code first.", file=sys.stderr
        )
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run shut-up eval cases and save a snapshot."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would run without calling the claude CLI.",
    )
    parser.add_argument(
        "--case",
        metavar="ID",
        help="Run a single case by its ID.",
    )
    parser.add_argument(
        "--model",
        metavar="MODEL",
        default=DEFAULT_MODEL,
        help=f"Claude model to use (default: {DEFAULT_MODEL}).",
    )
    args = parser.parse_args()

    if not SKILL_MD.exists():
        print(f"ERROR: SKILL.md not found at {SKILL_MD}", file=sys.stderr)
        sys.exit(1)

    skill_content = SKILL_MD.read_text()
    skill_sha = hashlib.sha256(skill_content.encode()).hexdigest()
    cases: list[dict] = json.loads(CASES_FILE.read_text())

    if args.case:
        cases = [c for c in cases if c["id"] == args.case]
        if not cases:
            print(f"ERROR: no case with id={args.case!r}", file=sys.stderr)
            sys.exit(1)

    if args.dry_run:
        print(f"SKILL.md sha256: {skill_sha[:12]}...")
        print(f"model: {args.model}")
        print(f"{len(cases)} case(s) would run:\n")
        for case in cases:
            label = "with skill" if case["use_skill"] else "no skill"
            print(f"  [{case['id']}] ({label})")
            print(f"    task: {case['task']!r}")
        return

    # Wipe and recreate sandbox so cases don't bleed into each other.
    if SANDBOX_DIR.exists():
        shutil.rmtree(SANDBOX_DIR)
    SANDBOX_DIR.mkdir()

    print(f"Running {len(cases)} case(s)...")
    results = []

    for case in cases:
        print(f"  [{case['id']}]", end=" ", flush=True)
        system_prompt = (
            build_system_prompt(skill_content) if case["use_skill"] else None
        )
        outcome = run_case(case["task"], system_prompt, args.model)
        results.append(
            {
                "id": case["id"],
                "task": case["task"],
                "use_skill": case["use_skill"],
                **outcome,
            }
        )
        match outcome["returncode"]:
            case 0:
                status = "ok"
            case -1:
                status = "timeout"
            case rc:
                status = f"exit={rc}"
        print(status)

    snapshot = {
        "metadata": {
            "generated_at": datetime.now(UTC).isoformat(),
            "model": args.model,
            "skill_md_sha256": skill_sha,
            "claude_version": get_claude_version(),
            "case_count": len(results),
        },
        "results": results,
    }

    SNAPSHOTS_DIR.mkdir(exist_ok=True)
    out = SNAPSHOTS_DIR / "results.json"
    out.write_text(json.dumps(snapshot, indent=2) + "\n")
    print(f"\nSnapshot saved → {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
