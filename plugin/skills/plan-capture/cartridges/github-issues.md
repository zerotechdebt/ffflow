---
name: github-issues
port: tracker
ffflow: ">=0.5.0"
provides: [create-epic, create-task, link, view, list-children, comment, transition, close]
---
# Capture cartridge: GitHub Issues

## Purpose

GitHub backend for the tracker protocol defined in `plan-capture`. Capture creates one epic issue and N task issues; the work skills read, transition and close them. Everything runs through `gh`.

## When to invoke

Loaded by `plan-capture`, `work-issue`, `work-epic` and `work-fanout` when `.ffflow/config.yaml` has `capture: github-issues` (the default). Not invoked directly.

## Prerequisites

- `gh auth status` reports OK.
- Repository has a remote on GitHub.
- Project-board fields only: the token has the `project` scope (`gh auth refresh -s project`).

## Concept mapping

| Protocol | GitHub |
|---|---|
| Epic | Issue with label `epic` + `ffflow-epic` |
| Task | Issue with labels `ffflow-task` + `epic-<epic-id>` |
| Dependency | Comment on the depending issue (GH has no first-class dep field) |
| Spec back-link | Inline in issue body, "Spec back-link" line in Working notes |
| RID range (L3) | Label `rid-AUTH-001..003` (dashes; no slashes — GH label limitation) |
| Native sub-issue (optional) | Task attached under the epic via the sub-issues API |
| Status (optional) | A single-select field on a GitHub Projects board |

The labels are the contract (integration surface §3). Sub-issues and board fields are extra views on top; turning them on never removes or replaces a label, and `list-children` still resolves by label.

## Configuration (all optional)

```yaml
tracker:
  sub_issues: true          # also attach each task to its epic as a native sub-issue
  project:                  # also add epic and tasks to a GitHub Projects board
    owner: <org-or-user>
    number: <project-number>
    status_field: Status    # single-select field that transition sets; default Status
  status_map:               # values are option names of status_field
    in_progress: "In Progress"
    in_review: "In Review"
    done: "Done"
```

## Capabilities

```yaml
sub_issues: optional              # tracker.sub_issues: true
project_fields: optional          # tracker.project
closes_keyword: default-branch-only
issue_ref: '^#?[0-9]+$'
transports: [cli]
```

- `closes_keyword`: `Closes #<n>` in a PR body closes the issue only when the PR merges into the repo's default branch (`gh repo view --json defaultBranchRef -q .defaultBranchRef.name`). Into any other base it does nothing, so the work skills close explicitly.
- `issue_ref`: `42` or `#42`, an issue in the current repository.
- `transports`: `gh` only (`gh api` covers REST). Any other `tracker.transport` → stop and say so.

## Verbs

**Text goes through files.** Titles, bodies and comments carry plan, issue and review text, which can hold backticks, `$(…)` and quotes. Write each to a temp file with the Write tool and pass it as `--body-file <file>` (titles: `--title "$(cat <file>)"`; command-substitution output isn't re-parsed). Never paste the text inside a quoted shell argument.

### create-epic

```bash
gh issue create \
  --title "Epic: <plan title from plan.md>" \
  --label "epic,ffflow-epic" \
  --body-file "$TMPDIR/epic-body.md"   # the epic body per protocol
```

Returns the issue number. On re-capture, update instead: `gh issue edit <epic-id> --title "$(cat "$TMPDIR/epic-title")" --body-file "$TMPDIR/epic-body.md"`. With `tracker.project`, add it to the board ([Board items](#board-items)).

### create-task

```bash
gh issue create \
  --title "T<N> — <task title>" \
  --label "ffflow-task,epic-<epic-id>" \
  --body-file "$TMPDIR/task-N-body.md"   # the task body per protocol
```

On re-capture: `gh issue edit <task-id> --title "$(cat "$TMPDIR/task-N-title")" --body-file "$TMPDIR/task-N-body.md"`.

**Title ordinal prefix (required).** The execution order is burned into the title so `work-epic` sorts on it (its "Issue ordering" invariant) rather than on unreliable issue numbers. For both roadmap and single-slice plans, use `T<N> — `, where `<N>` is the task's 1-based position in the phase's dependency-ordered task list (`task-1` → `T1`), e.g. `T1 — Add password validator`. Use a plain ` — ` (space–em-dash–space) between the ordinal and the task title. Never create a task issue without the prefix.

**Sub-issue (with `tracker.sub_issues: true`).** The endpoint takes the issue's numeric **id**, not its number:

```bash
TASK_ID=$(gh api repos/{owner}/{repo}/issues/<task-id> --jq .id)
gh api repos/{owner}/{repo}/issues/<epic-id>/sub_issues -F sub_issue_id="$TASK_ID"
```

`-F` sends the id as an integer, which the endpoint requires. On re-capture, skip tasks already attached (`gh api repos/{owner}/{repo}/issues/<epic-id>/sub_issues --jq '.[].number'`).

With `tracker.project`, add it to the board ([Board items](#board-items)).

### link

GitHub has no first-class dependency field. Comment on the dependent:

```bash
gh issue comment <dependent> --body "Depends on #<prerequisite> — block until that ships."
```

The `Depends on #<n>` line start is part of the integration surface (§3). Keep it.

### view

```bash
gh issue view <n> --json number,title,body,state,labels,url
```

`state` is `OPEN` or `CLOSED`; `CLOSED` is done.

### list-children

```bash
gh issue list --label "epic-<epic-id>" --state open --limit 100 --json number,title,state,labels
```

`--state all` for `all`. Labels are the source of truth even with sub-issues on.

### comment

```bash
gh issue comment <n> --body-file "$TMPDIR/comment.md"
```

### transition

Issues have only open and closed. Without `tracker.project` there is nothing to move: print `transition skipped: github-issues has no status field without tracker.project` and carry on. Never express status as a label, and never close or reopen here. Labels such as `ready` belong to integrators; open/closed belongs to `close`.

With `tracker.project`, set `status_field` on the issue's board item to `status_map.<key>`:

```bash
PROJECT_ID=$(gh project view <number> --owner <owner> --format json --jq .id)
gh project field-list <number> --owner <owner> --format json \
  --jq '.fields[] | select(.name=="<status_field>")'   # gives the field id and its options (id, name)
ITEM_ID=$(gh project item-list <number> --owner <owner> --limit 500 --format json \
  --jq '.items[] | select(.content.number==<n>) | .id')
gh project item-edit --id "$ITEM_ID" --project-id "$PROJECT_ID" \
  --field-id <field-id> --single-select-option-id <option-id-for-status_map.<key>>
```

On a board spanning several repositories, match the item's repository as well as its number. If the issue isn't on the board, add it first. If no option has the mapped name, stop and report it; don't create options.

### close

Skip if `view` says `CLOSED`. Otherwise (one issue per invocation):

```bash
gh issue close <n> -c "$(cat "$TMPDIR/close-comment.md")"
```

With `tracker.project` and `status_map.done`, also run `transition <n> done` so the board agrees.

### Board items

Shared by `create-epic` and `create-task` when `tracker.project` is set:

```bash
gh project item-add <number> --owner <owner> --url <issue-url> --format json --jq .id
```

Capture adds items but never sets their status.

## Capture specifics

Task body ends with the standard `## Working notes` block from the protocol:
```markdown
- Branch: `task/<plan-slug>/task-N-<short-title>`
- Epic: #<epic-id>
- Spec back-link: <spec section this advances>
- Roadmap: docs/roadmap/<slug>/phases/phase-N.md   (for roadmap plans only)
- Depends on: #<other-issue-id> (or "None")

To start work: `/work-issue <this-issue-id>`
```

The roadmap back-link is mandatory when the plan came from `plan-roadmap` (i.e., when `captured.json` will have a `roadmap` key). Single-slice plans omit it.

Per phase, the cartridge creates a phase-epic issue holding the phase's tasks. Phase-epic body includes:
- Phase title, scope, success criteria (from `phases/phase-N.md`).
- `Roadmap: docs/roadmap/<slug>/phases/phase-N.md` as the first line of the body.
- Task list with placeholders, filled in after task creation.

### Update epic with real issue numbers

After all task issues exist, patch the epic body's checklist with real issue numbers, **in ordinal order** — the title already carries the ordinal, so the line reads `- [ ] #<n> <full task title>`:

```markdown
## Tasks
- [ ] #103 T1 — Repository placement and synchronization
- [ ] #104 T2 — Paseo installation and change classification
```

Apply it with `create-epic`'s update form (`gh issue edit <epic-id> --body-file <patched body file with real #s>`).

### Verify the ordinal prefix (guardrail)

Before returning the map to `plan-capture`, re-read the titles of the issues just created/patched (`list-children` with `all`) and confirm every task title matches `^T\d+ — `:

```bash
gh issue list --label "epic-<epic-id>" --state all --limit 500 --json number,title \
  --jq '.[] | select(.title | test("^T[0-9]+ — ") | not) | "MISSING ORDINAL: #\(.number) \(.title)"'
```

Any output means generation regressed — report the offending issues to `plan-capture` and stop; do not leave an epic with unordered titles.

### Write captured.json

```json
{
  "backend": "github-issues",
  "epic": "https://github.com/<org>/<repo>/issues/100",
  "tasks": {
    "task-1": "https://github.com/<org>/<repo>/issues/101"
  },
  "captured_at": "<UTC ISO>"
}
```

## Error handling

- `gh` not authenticated → return error to the caller so it can stop cleanly.
- API rate limit → back off and retry once; otherwise report and leave state in `captured.json` for resume.
- Partial failure (some succeeded) → `captured.json` records what succeeded; resume continues from there.
- Sub-issue or board call fails → report it and continue; the labels already carry the contract.

## Anti-patterns

- Don't close or transition anything during capture. Capture is one-way.
- Don't apply, remove or read the `ready` label. It's reserved for integrators.
- Don't let sub-issues or board fields replace the labels.
- Don't `gh issue close` the epic when all tasks close — `work-epic` closes it after a human confirms the merge.
- Don't restate the protocol — it lives in `plan-capture`. Refer to it.
