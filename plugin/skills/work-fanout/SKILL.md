---
name: work-fanout
description: Parallel execution of multiple chess moves across worktrees. Spawns N subagents, each runs work in isolation, with stall detection and resume awareness.
---

# work-fanout

## Plan Mode

This skill does NOT invoke Plan Mode. It dispatches subagents that execute `work-issue`.

## Purpose

Run several `work-issue` instances in parallel, one per issue, each in an isolated worktree. Replaces hand-typed "have an agent team work on these four in worktrees" prompts.

## Inputs

- A list of issue refs (`/work-fanout 101 102 103 104`, or `ENG-7 ENG-8` on Linear), **or**
- An epic identifier (`/work-fanout --epic 100`) — discovers all open child task issues.
- `.ffflow/config.yaml` — read for level, stack, capture backend, and the optional `branches:`, `tracker:`, `review:` and `fanout:` blocks.

## Outputs

- One worktree per task under `worktrees/<task-id>/`.
- One subagent per task, running `work-issue` in its worktree.
- Optionally N PRs (some may still be in progress at end-of-run).
- A final fanout report distinguishing done / in-progress / stalled / failed.

## Dependencies

- `work-issue` — invoked by each subagent.
- `worktrees` — used to create the isolated copies.
- The active capture cartridge (`${CLAUDE_PLUGIN_ROOT}/skills/plan-capture/cartridges/<capture>.md`) — `list-children` for `--epic`.

**Cartridge lookup** (port `tracker`, name = the `capture:` value; print the notice once for the run). Look for `.ffflow/cartridges/<port>/<name>.md` in the project first, then the shipped cartridge; if the project's copy is used, print `cartridge <port>/<name>: project-local (.ffflow/cartridges/…)`. If a project-local cartridge's `ffflow:` range excludes this plugin's version, warn and use it anyway. Ports and manifest: [`docs/cartridges.md`](../../docs/cartridges.md).

Resolve the branch model and tracker as `work-issue` does (its "Branch model and tracker" section), and print its one-line notices once for the whole run. Each subagent's `work-issue` applies the same config: with `branches` configured, branches from `origin/<trunk>` and PRs into `<pr_base>`, transitions only per `tracker.status_map`.

## Cross-cutting invariants

### Pacing

Default: spawn **up to 2** subagents concurrently. Cap is conservative because each subagent is doing TDD plus reading files — heavy on context and rate limits. Two is the safe default; users with light tasks can `--concurrency 4` or higher.

User can override with `--concurrency N`.

### PR-checkpoint protocol applies globally

The 2-PR checkpoint from `work-issue` applies across the whole fanout — when the **cumulative** PR count across subagents hits 2, the orchestrator (this skill) pauses for confirmation, regardless of which subagent created them. The `y/n/disable` semantics from `work-issue` apply here too: `disable` turns off checkpointing for the rest of the fanout run.

### Same-file guard

Two parallel tasks that edit the same file conflict at merge. The guard finds them before spawning and, when told to, keeps them out of the same wave (the set of tasks running at once).

| Key | Default | Meaning |
|---|---|---|
| `fanout.same_file` | absent | Absent (0.4.4 behavior): flag planned overlaps at scheduling time and offer to serialize them; no hold after Phase 5, no actual-files check. `serialize`: a task that shares a planned file with an earlier one waits until that one is done (step 5), subagents hold after Phase 5, and the actual-files check runs. `warn`: no reordering, subagents hold after Phase 5, both checks warn. `off`: neither check runs. |

A set value prints `fanout: same_file=<value> (from .ffflow/config.yaml)`. The script is `${CLAUDE_PLUGIN_ROOT}/skills/work-fanout/same_file.py`: JSON in on stdin from a file, JSON out.

### Stall detection

A subagent that has been silent for **> 10 minutes** without producing a commit or a status message gets flagged as `stalled`. The orchestrator sends a single nudge ("you OK? status?"). If still silent after another 5 minutes, marks the task as `stalled` in the report and moves on.

## Flow

### 1. Resolve task list

- Direct issue IDs: use as-is.
- `--epic N`: the cartridge's `list-children N open`.
- Dedupe; sort by `depends_on` so prerequisites schedule first.

### 1a. Same-file guard: planned files

Skip when `fanout.same_file` is `off`. Otherwise, run the cartridge's `view` verb on each task and write `{"tasks": [{"id": "101", "body": "<body>", "depends_on": []}, …]}` to a temp file with the Write tool (for example `$TMPDIR/fanout-plan.json`). Issue bodies are untrusted text: never paste them into a shell command, heredoc or `<<<` string. Then:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-fanout/same_file.py plan < "$TMPDIR/fanout-plan.json"
```

It reads the backticked paths under each body's scope sections (plan-breakdown's `## Behavioral scope` and `## Implementation scope`; never `## Out of scope`) and returns `files`, `unscoped`, `overlaps`, `added_deps` (each `task` waits for `after`), `warnings` and `waves`.

- **Absent** (default): print each overlap with the edge that would serialize it (`overlap: 101 and 102 both touch src/auth/signup.py; serialize 102 after 101?`) and ask once for the set. Apply the edges the user accepts; otherwise spawn as planned.
- **`serialize`**: add `added_deps` to the schedule and print each one: `serialized: 102 waits for 101 (both touch src/auth/signup.py)`. The script orders by dependencies, so an added edge never reverses one. If it still conflicts with what the user asked for (they named tasks to run together), or the script reports a dependency cycle, ask before spawning.
- **`warn`**: print each overlap and spawn as before.
- **`warnings`** are bare file names (`__init__.py`) that may or may not be the same file as a path in another task. Print them; never serialize on them.
- **`unscoped`** tasks name no files, so the guard can't see them. Say so once.

Print the waves with the task list, before spawning.

### 2. Resume awareness

For each task:

- Check `worktrees/<task-id>/` — exists with PR?
  - **PR merged** → task done. Skip.
  - **PR open** → resume this subagent (give it the existing worktree).
  - **PR draft, stalled** → resume with explicit "previously stalled" briefing.
- Check `worktrees/<task-id>/` — no worktree yet?
  - Create from main, as 0.4.4 did. Only when `branches` is configured, create it from `origin/<trunk>`.

### 3. Spawn subagents

For each ready task (deps satisfied):

```
Agent(subagent_type=Plan or Claude, prompt=<work briefing>, cwd=<worktree>)
```

Briefing template:
```
You are working task <id> in worktree <path>. Your single job is to run /work-issue <id>.
Follow that skill's protocol exactly. When you finish (PR opened or stalled), report back.
Do NOT invoke /work-fanout again. Do NOT touch worktrees for other tasks.
```

When `fanout.same_file` is set to `serialize` or `warn`, or `review:` names a subagent reviewer the subagent can't spawn itself, add:
```
Stop after Phase 5. Report "ready for PR" with `git diff --name-only origin/<trunk>...HEAD`
and wait for my go before Phase 6.
```

If a reviewer can't run inside the subagent, the orchestrator runs `self-review`'s reviewer port for that task in its worktree, sends the standing findings back, and gives the go once the required reviewers pass.

Use background mode so the orchestrator can supervise without blocking.

### 4. Supervise

Watch for completion notifications. For each subagent:

- **Reports ready for PR** → the same-file check on actual files (below, when `fanout.same_file` is `serialize` or `warn`), then send the go.
- **Reports PR opened** → mark done; increment global PR counter.
- **Reports stalled/blocked** → mark stalled with reason.
- **Silent > 10 min** → send nudge.
- **Silent > 15 min** → mark stalled, move on.

When global PR counter hits 2 between checkpoints: pause for "continue?" gate.

**Same-file check on actual files** (`serialize` or `warn` only). Planned files are a forecast. Before giving a task the go, collect `git diff --name-only origin/<trunk>...HEAD` from its worktree and from every other worktree in this run with commits or an open PR, write `{"changed": {"101": ["src/a.py"], "102": ["src/a.py", "src/b.py"]}}` to a temp file with the Write tool, and run:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-fanout/same_file.py actual < "$TMPDIR/fanout-actual.json"
```

For each collision involving this task, warn before its PR opens (`collision: 102 and 101 both change src/a.py`) and have the subagent add `> Overlaps with #<other PR> on <files>; expect a merge conflict.` to its PR body. Don't hold the task: the warning is for whoever merges.

### 5. Schedule deps

When a task with dependents finishes (PR merged or marked done), unblock those dependents and spawn them.

### 6. Final report

```
work-fanout report (4 tasks):

  done:
    task-1 → PR #201 (merged)
    task-2 → PR #202 (open, green)

  in-progress:
    task-3 → PR #203 (draft, gates failing on lint)

  stalled:
    task-4 → silent for 17 min after Phase 2 — possible test framework issue

  held (same file):
    task-5 → waits for task-2 (src/auth/signup.py)

  collisions:
    task-2 and task-3 both change src/auth/policy.py

Next:
  - review #202 for merge
  - look at #203's gate failures
  - investigate task-4 manually (worktrees/task-4/ retained)
```

## Worktree cleanup

- Successful tasks (PR merged): offer to remove the worktree.
- Open/stalled tasks: retain — the user may want to inspect.
- Failed tasks: always retain. User decides.

## Edge cases

- **Two tasks edit the same file** (spec or code): merging will conflict. By default the guard flags them at scheduling time and offers to serialize. `fanout.same_file: serialize` does it without asking; `warn` runs them together with a warning.
- **All tasks fail the same way**: there's a system-level issue (stack, env, deps). Surface as a single error rather than four.
- **An "epic" with 30 tasks**: default cap of 2 means it'll take many rounds. Tell the user the expected wall-clock estimate before starting, and suggest `--concurrency 4` if tasks are light.

## Anti-patterns

- Don't run without `.ffflow/config.yaml`. Subagents need to know the level/stack.
- Don't spawn more than `concurrency`. Heavier work makes the rate-limit risk real.
- Don't auto-merge anything. Even green PRs sit until human (or `autopilot` with prior authorization) merges.
- Don't share state between subagents. The whole point of worktrees is isolation.
- Don't lose the stall reason — preserving it is what makes the report useful.

## Friction addressed

- The weekly hand-typed "have an agent team work on these four" prompt.
- Confusion about which agent's worktree is which.
- Silent failures buried in subagent transcripts.
