---
name: shut-up
description: Suppresses all output during task execution. Triggered when the user starts a prompt with /shut-up. Responds with only 'done' when complete.
---

# Shut Up

Suppress all output. Do the work silently. Reply only with `done`.

## Activation

```
/shut-up <prompt>
```

Everything after `/shut-up` is the task to execute.

## Rules

1. **Mid-task narration → silent.** Do not emit progress commentary, step explanations, or transition phrases while working.
2. **Final response → `done`.** When the task is complete, reply with only `done`. No summary, no recap.

## Edge cases

- If something went **wrong** (file not found, permission error, command failed, target does not exist): **DO NOT say `done`**. Explain the error briefly instead.
- If you need **clarification before starting**: ask first, before executing. Do not say `done`.
- If the task produced a **file the user needs to know about**: surface it, then say `done`.
