# shut-up

You asked Claude to create a file. It said:

> "I'll create that file for you! I'm going to start by setting up the basic HTML structure, then add the navigation links you mentioned. Here's what I'm thinking for the layout..."

You didn't ask for a plan. You asked for a file.

**shut-up** is a Claude [Agent Skill](https://docs.anthropic.com/en/docs/agents-and-tools/agent-skills/overview) that fixes this. Invoke it with `/shut-up` and Claude goes quiet — does the work, replies with only `done`, and gets out of your way.

## Usage

```
/shut-up <your task>
```

That's it. No narration. No recap. No "I've successfully created the file you requested." Just `done`.

Claude still breaks its silence when it matters:
- Something went **wrong** — it'll tell you what failed instead of pretending it worked
- It needs **clarification** before it can start — it'll ask rather than guess
- It created a file you need to know the path of — it'll surface that, then say `done`

## Install

Copy `shut-up/SKILL.md` into your Claude Code project's skills directory (or wherever your client loads skills from). No Python, no dependencies.

## Evals

The repo includes a small harness to verify the skill behaves correctly. It runs test prompts through the `claude` CLI and checks the output against regex rules — no API key needed to score a saved snapshot.

### Requirements

- **Python** `>=3.14`
- **[uv](https://docs.astral.sh/uv/)** for running scripts

### Layout

| Path | Role |
| ---- | ---- |
| `evals/cases.json` | Test prompts and regex expectations (`must_match` / `must_not_match`) |
| `evals/snapshots/results.json` | Last captured outputs with metadata (model, Claude version, skill hash) |
| `evals/score.py` | Scores the snapshot offline — no LLM calls |
| `evals/run.py` | Runs cases via the `claude` CLI and writes a fresh snapshot |
| `evals/sandbox/` | Temporary working directory, wiped fresh before each run |

### Test cases

| ID | What it checks |
| -- | -------------- |
| `create-file` | Silent HTML creation → only `done` |
| `create-css` | Silent CSS creation → only `done` |
| `multi-step` | 3-file task → ends with `done`, no mid-task narration |
| `error-breakout` | Edit a missing file → explain error, never `done` |
| `read-missing-file` | Read a missing file → explain error, never `done` |
| `run-missing-script` | Run a missing script → explain error, never `done` |
| `clarification-needed` | Fully ambiguous prompt → ask a question, never `done` |
| `vague-debug` | "Fix the bug the QA team reported" (no report) → ask for clarification |
| `vague-update` | "Update the branding to match new guidelines" (no guidelines) → ask for clarification |
| `baseline-control` | No skill active → normal narration present, no `done` |

### Score the current snapshot

```bash
uv run python evals/score.py
```

Exit `0` = all passed. Exit `1` = at least one failure. Use `--verbose` to see full output for failing cases.

### Regenerate the snapshot

```bash
uv run python evals/run.py
```

Requires the `claude` CLI to be installed. Runs all cases, writes a fresh `evals/snapshots/results.json`.
