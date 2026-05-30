# Codex LongRunner

`Codex LongRunner` is a Windows desktop tool for people who want `codex` to keep working through long project plans for hours, not just stop after one reply.

Its core design is not "keep squeezing everything into one conversation until context gets compressed and messy."  
Instead, it can hand work off from old conversations to new ones, while externalizing learned project memory into the root `AGENTS.md`.

That means:

- it does not rely only on blind in-thread context compression
- it can rotate into fresh conversations when context gets heavy
- it preserves continuity by appending project knowledge to `AGENTS.md`
- it can keep long-running projects moving for hours with less memory drift

This repository is currently published for installer distribution first.

## Why It Is Different

Most tools that "continue automatically" still keep pushing one conversation harder and harder until the context becomes slower, more compressed, and easier for the model to forget.

`Codex LongRunner` is built around a different workflow:

1. keep working through the current plan
2. detect when context usage is getting too high
3. summarize newly learned project knowledge out to `AGENTS.md`
4. start a fresh conversation
5. continue the same project with a cleaner context window

This makes it much more practical for multi-hour project execution.

## What It Does

- Runs multiple projects in parallel
- Lets each project use its own plan, conversation name, model, and effort level
- Automatically continues after a Codex turn finishes
- Rotates to a new conversation when context usage gets near a threshold
- Appends newly learned project knowledge to the root `AGENTS.md` before rotation
- Supports "do not interrupt me" behavior except where `AGENTS.md` requires a stop
- Can pause only when project rules require confirmation
- Lets you keep using Codex manually for your own work at the same time
- Shows conversation output, current step, context usage, and estimated completion time
- Exports conversation records as `MD` or `TXT`

## Current Release Format

This repository may contain only the Windows installer / packaged build first.

If source code is not published in the same release, that is intentional for now.

## Requirements

Before using the app, the target Windows PC should already have:

- `Codex Desktop`
- a working `codex` CLI login
- permission to run `codex` from PowerShell

Check this first:

```powershell
codex --version
```

If PowerShell cannot print a version number, `Codex LongRunner` will not work correctly.

## Quick Start

1. Install and open `Codex LongRunner`.
2. Select a project root.
3. Make sure the project has a root `AGENTS.md`.
4. Paste a plan directly into the plan box, or point to `plan.md`.
5. Choose conversation name, model, effort level, and context threshold.
6. Click `运行`.

## Best Use Case

`Codex LongRunner` is especially useful when you want:

- a project to keep moving for several hours
- multiple projects to run independently
- the software to disturb you as little as possible
- interruptions only when `AGENTS.md` rules require them
- Codex automation running in the background while you still do your own manual Codex work

## Plan Input

You can paste:

- a Markdown checklist
- a freeform implementation plan
- a spec / task description in plain language

The app can normalize ordinary plan text into executable checklist items.

Recommended size:

- under `200,000` characters

Very large plans increase startup latency and token usage.

## How It Works

For each active project, the app:

1. reads the project root `AGENTS.md`
2. appends newly learned project knowledge to `AGENTS.md` when needed
3. sends the next focused instruction to Codex
4. waits for the turn to finish
5. continues automatically unless the run is paused or stopped
6. opens a new conversation when context usage reaches the configured threshold

The old conversation is not reused after rotation.  
This reduces excessive context compression, slows memory drift, and keeps logs cleaner.

The result is closer to a real handoff workflow:

- the old conversation finishes its useful work
- project knowledge is written outward into `AGENTS.md`
- the next conversation starts with a cleaner window
- the long project continues without depending on one bloated thread

## Conversation Records

The app supports:

- built-in conversation output view
- separate window view
- one-click open of raw conversation record
- export to `MD`
- export to `TXT`
- custom save path for `conversation.jsonl`

## Important Behavior

- Changing model or effort during a running turn does not change the active turn immediately
- The app can be configured to avoid disturbing you before the whole plan is complete
- If `AGENTS.md` requires confirmation for risky actions, those rules still win
- `Pause takeover` waits for the current turn to finish, then stops auto-continuation
- `Continue` resumes a paused run
- `Stop run` stops after the current turn finishes
- Deleting a project in the UI only moves the tab into the app recycle bin; it does not delete the disk project

## Scope and Safety

This tool can drive real code changes through Codex.  
You should use clear project rules in `AGENTS.md`, especially for:

- deletion rules
- deployment restrictions
- server changes
- confirmation requirements

## Recommended GitHub Release Assets

If you publish installer-only releases, use names like:

- `CodexLongRunner-Setup-v0.6.0.exe`
- `CodexLongRunner-v0.6.0.zip`

## Support

When reporting problems, attach:

- a screenshot
- the run log
- the conversation record if relevant

Contact:

- Email: `xiaojuner_2005@foxmail.com`
- WeChat: `F2280417825`
- https://linux.do/
