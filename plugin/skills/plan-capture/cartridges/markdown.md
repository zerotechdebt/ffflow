---
name: markdown
port: tracker
ffflow: ">=0.5.0"
provides: [create-epic, create-task, link, view, list-children, comment, transition, close]
---
# Capture cartridge: Markdown (file-based)

## Purpose

Local backend for the tracker protocol defined in `plan-capture`. No external dependencies — task work items are markdown files in the repo. Good for solo projects, offline work, or repos where GitHub/Linear/Jira isn't appropriate.

The "API" here is filesystem reads and writes.

This cartridge owns the **task layer** only. The **roadmap layer** is plan-capture's own concern and always lands in `docs/roadmap/<slug>/` regardless of cartridge.

## When to invoke

Loaded by `plan-capture`, `work-issue`, `work-epic` and `work-fanout` when `.ffflow/config.yaml` has `capture: markdown`.

## Concept mapping

| Protocol | Markdown |
|---|---|
| Epic-equivalent (per phase, or per plan for single-slice) | `docs/tasks/<slug>/phase-P/EPIC.md` (single-slice: `docs/tasks/<slug>/EPIC.md`) |
| Task | `docs/tasks/<slug>/phase-P/task-N.md` (single-slice: `docs/tasks/<slug>/task-N.md`) |
| Dependency | `**Depends on:** task-X` (same phase) or `phase-Q/task-X` (another phase) line in the task file |
| Spec back-link | Inline in task body |
| Roadmap back-link | `Roadmap: docs/roadmap/<slug>/phases/phase-N.md` line in working notes |
| Index | `docs/tasks/<slug>/TASKS.md` |
| Status | `**Status:**` line at the top of the file, mirrored in `TASKS.md` |
| Comment | Entry under a `## Comments` section at the end of the file |

## Output layout

```
docs/
├── roadmap/<slug>/           # roadmap layer — owned by plan-capture, not this cartridge
│   ├── roadmap.md
│   ├── decisions.md
│   └── phases/
│       ├── phase-1.md
│       └── phase-2.md
└── tasks/<slug>/             # task layer — this cartridge writes here
    ├── phase-1/
    │   ├── EPIC.md
    │   ├── task-1.md
    │   └── task-2.md
    ├── phase-2/
    │   ├── EPIC.md
    │   └── task-1.md         # numbering restarts per phase
    └── TASKS.md              # local index for this slug
```

**Task numbers restart in each phase**, as the protocol defines them: `N` is the task's 1-based position in its phase's dependency-ordered list, the same `N` as the `T<N>` title ordinal. So the first task of phase 2 is `phase-2/task-1.md`, titled `T1 — …`. The phase directory keeps two phases' `task-1.md` apart.

Two sibling subtrees under `docs/`:
- `docs/roadmap/<slug>/` — rationale, never deleted.
- `docs/tasks/<slug>/` — work items, can be deleted after roadmap completion.

For single-slice plans (no roadmap), there are no phase directories: the cartridge writes `docs/tasks/<slug>/EPIC.md` and `docs/tasks/<slug>/task-N.md` directly.

## Capabilities

```yaml
sub_issues: no                  # epic membership is the directory
project_fields: yes             # the **Status:** line
closes_keyword: no
issue_ref: '^[^\s]+\.md$'
transports: [file]
```

- `issue_ref`: a repo-relative path to a task or epic file, e.g. `docs/tasks/<slug>/phase-2/task-1.md`.
- `transports`: plain file access. `tracker.transport` is ignored.

## Verbs

Every write is staged, never committed (see Conventions). On a work branch, the work skill's next commit carries it.

### create-epic

Write the epic file per **Create epic file** below. The ref is its path. On re-capture, rewrite the body and keep the `**Status:**` line.

### create-task

Write the task file per **Create each task file** below and add its `TASKS.md` row. The ref is its path. On re-capture, rewrite the body and keep the `**Status:**` line and any `## Comments`.

### link

Add the prerequisite to the dependent's `**Depends on:**` line (`task-X` in the same phase, `phase-Q/task-X` across phases) and to its `TASKS.md` row.

### view

Read the file. Title is the `# ` heading; state is the `**Status:**` value. `done`, or the value of `tracker.status_map.done` when that's set, is done (`close` writes either); anything else is open.

### list-children

Epic ref is the epic file. List the `task-*.md` files in its directory, with title and `**Status:**`. For `open`, drop those that are done, by `view`'s rule: `done` or the `tracker.status_map.done` value.

### comment

Append `- <YYYY-MM-DD>: <text>` under `## Comments` at the end of the file, creating the section if absent.

### transition

Set `**Status:**` to `status_map.<key>` and update the `TASKS.md` row to match. A map in this backend's vocabulary:

```yaml
tracker:
  status_map:
    in_progress: in-progress
    in_review: in-review
    done: done
```

### close

Skip if `view` says done. Otherwise run `comment`, then set `**Status:**` to `status_map.done` if set, else `done`, and update the `TASKS.md` row.

## Capture specifics

### Create epic file (`docs/tasks/<slug>/phase-P/EPIC.md`, or `EPIC.md` for single-slice)

Body per the protocol's epic shape, plus `**Status:** open` at top. For roadmap plans, body includes a `Roadmap: docs/roadmap/<slug>/phases/phase-P.md` line.

### Create each task file (`docs/tasks/<slug>/phase-P/task-N.md`, or `task-N.md` for single-slice)

```markdown
# T<N> — <title>

**Status:** open
**Epic:** [EPIC](EPIC.md)
**Depends on:** task-X, phase-Q/task-Y (or "None")

<body of <plan-dir>/tasks/task-N.md verbatim>

---
## Working notes
- Branch: `task/<plan-slug>/task-N-<short-title>`
- Spec back-link: <link>
- Roadmap: docs/roadmap/<slug>/phases/phase-P.md   (for roadmap plans only)

To start work: /work-issue docs/tasks/<slug>/phase-P/task-N.md
```

`<plan-slug>` is the slug of the phase's own plan, so branch names stay distinct across phases even though task numbers restart.

### Index file (`docs/tasks/<slug>/TASKS.md`)

```markdown
# Tasks index — <slug>

| ID | Phase | Title | Status | Depends |
|---|---|---|---|---|
| phase-1/EPIC | 1 | <phase title> | open | — |
| phase-1/task-1 | 1 | T1 — <title> | open | — |
| phase-1/task-2 | 1 | T2 — <title> | open | phase-1/task-1 |
| phase-2/EPIC | 2 | <phase title> | open | phase-1 |
| phase-2/task-1 | 2 | T1 — <title> | open | phase-1/task-2 |
```

For single-slice plans, omit the Phase column and the `phase-P/` prefix.

Re-runs update the table rows but preserve any user-edited Status column.

### Write captured.json (in `<plan-dir>`)

```json
{
  "backend": "markdown",
  "roadmap": "docs/roadmap/<slug>/",
  "phases": {
    "phase-1": {
      "epic": "docs/tasks/<slug>/phase-1/EPIC.md",
      "tasks": { "task-1": "docs/tasks/<slug>/phase-1/task-1.md" }
    },
    "phase-2": {
      "epic": "docs/tasks/<slug>/phase-2/EPIC.md",
      "tasks": { "task-1": "docs/tasks/<slug>/phase-2/task-1.md" }
    }
  },
  "captured_at": "<UTC ISO>"
}
```

For single-slice plans, no `roadmap` key; `phases` is one implicit phase.

## Status tracking

Markdown is the tracker. Status lives at the top of each task file (`**Status:** open | in-progress | in-review | done | blocked`) and is mirrored in the per-slug `TASKS.md`.

The work skills move it only through the verbs: `close` sets `done` after a human confirms the merge, and `transition` sets `in-progress` / `in-review` only when `tracker.status_map` maps them.

## Conventions

- Task files live in `docs/tasks/<slug>/` (sibling to `docs/roadmap/<slug>/`).
- One file per task. No multi-task files.
- Task numbers restart per phase; the `phase-P/` directory keeps them apart. Never number across phases: a task's file number and its `T<N>` title ordinal must agree.
- Captures made before 0.4.4 numbered across phases in one flat directory. Leave in-flight ones as they are (their `captured.json` still maps them); new captures use the phase layout.
- Per-slug `TASKS.md` index lives inside the slug dir.
- Markdown links between files use repo-relative paths.
- Stage the writes but don't commit — same rule as plan-capture's roadmap layer. User owns the commit.

## Lifecycle and cleanup

Task files in `docs/tasks/<slug>/` are durable but **not permanent** — when a slug's work is fully shipped, the `docs/tasks/<slug>/` tree can be removed. The rationale lives in `docs/roadmap/<slug>/` and stays.

A reasonable archive pattern: move `docs/tasks/<slug>/` to `docs/tasks/_archive/<slug>/` once done. Don't auto-archive; the user decides.

## Overriding the location

If a project wants task files alongside the roadmap (single durable tree per slug), override via `.ffflow/stack.yaml`:

```yaml
markdown:
  task_layout: colocated   # docs/roadmap/<slug>/tasks/ instead of docs/tasks/<slug>/
```

Default is `siblings` (separate `docs/roadmap/` and `docs/tasks/`). Colocated is a single-tree option.

## Anti-patterns

- Embedding the full plan content in the EPIC file. The roadmap rationale lives in `docs/roadmap/<slug>/`; the EPIC file is a summary.
- Writing tasks to `docs/roadmap/<slug>/` instead of `docs/tasks/<slug>/` without the colocated override. Mixes layers.
- Auto-deleting completed task files. They're cheap and they're archaeology — archive instead.
- Hand-editing status in TASKS.md without updating the task file. They drift.
- Restating the protocol — it lives in `plan-capture`.

## Friction addressed

- Solo / offline projects that want FFFlow's discipline without setting up a tracker.
- Self-hosted repos where GitHub Issues isn't the canonical truth.
- Demo / tutorial projects where issue trackers add friction.
- Sealed roadmaps that need a durable home regardless of which tracker is configured (this cartridge handles the task layer; plan-capture handles the roadmap layer).
