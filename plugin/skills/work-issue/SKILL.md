---
name: work-issue
description: Execute one captured issue from cold-start to merged PR. Spec updates ship in the same PR. Level-aware: lint+test gates at L0, full quality gates at L3. For parallel multi-issue runs use work-fanout; for one PR per epic use work-epic.
---

# work-issue

## Plan Mode

This skill does NOT invoke Plan Mode. It executes a single chess move; planning is already done.

## Purpose

Take one captured issue (or task file) from cold-start to a PR. The spec change ships in the same PR as the implementation. At every level, the discipline is the same — only the artifacts scale.

## Inputs

- An issue ref in the active tracker's form: `42` or `#42` (GitHub), `PROJ-123` (Jira), `ENG-7` (Linear), or a task-file path (markdown).
- `.ffflow/config.yaml` — read for level, stack, capture backend, and the optional `branches:`, `tracker:` and `code_host:` blocks.

## Outputs

- A branch named per the task's `Branch:` field (typically `task/<plan-slug>/task-N-<short-title>`).
- A PR into `<pr_base>` (draft or ready, depending on local-validation results).
- Spec updates committed in the same PR.
- Module CLAUDE.md created or updated in the same PR when the change adds or reshapes a module.
- **Not** `.ffflow/audit.yaml` — this skill never writes it, even when it touches an audited file. Stamping is `/fff:audit`'s job; an editor stamping its own commit is self-certification, which is the exact failure the stamp exists to rule out. Editing an audited file legitimately makes it stale — that's for the next `/fff:audit` to discover, not to be pre-empted here.

## Dependencies

- `tdd-loop` — the red/green/refactor discipline.
- `self-review` — pre-PR checklist.
- Level-appropriate stack and methodology skills.
- The active capture cartridge (`${CLAUDE_PLUGIN_ROOT}/skills/plan-capture/cartridges/<capture>.md`) — every tracker operation is one of its verbs.

## Cross-cutting invariants

These are non-negotiable.

### PR-checkpoint protocol

When ≥ 2 PRs have been created in the current session, pause with a summary:

```
PRs created this session:
  #101 — task-1: ...  (status: open, draft=false, checks=pending)
  #102 — task-2: ...  (status: open, draft=false, checks=pending)

continue? (y/n/disable)
```

- `y` continues; counter resets.
- `n` stops the session.
- `disable` turns off PR-checkpointing for the rest of the session. One decision; no further nags.

The default is the every-2-PRs cadence. `disable` is for users who want to let a long fanout run uninterrupted after they've confirmed it's healthy. Counter and disable-state are session-local — they reset on next invocation.

### Local-validation gate

Before pushing a PR that contains anything other than spec-only changes:

- Either run the project's local repro/smoke (`just test`, `pytest`, `npm test`, level-appropriate) and confirm green, **or**
- State explicitly in the PR body why local validation wasn't possible (e.g., "requires external API access").

A non-spec-only PR with neither is a protocol violation.

### Branch model and tracker

Resolve once, at the start. Every branch, base and tracker call below comes from here; `work-epic` and `work-fanout` use the same rules.

| Name | From | Default |
|---|---|---|
| `<trunk>` | `branches.trunk` | `main` |
| `<pr_base>` | `branches.pr_base` | `<trunk>` |
| cartridge | `capture:` | `github-issues` |
| `<transport>` | `tracker.transport` | the cartridge's first listed transport |
| status map | `tracker.status_map` | none: no transitions |
| code host | `code_host` | `github`, the only one shipped; any other value → stop and say so |

Print one line for each non-default value before doing anything else, for example:

```
branch model: trunk=integ, pr_base=integ (from .ffflow/config.yaml)
tracker: jira via mcp, status_map set (from .ffflow/config.yaml)
```

Follow the config over any prose default here.

- **Tracker calls are verbs.** Load the cartridge and run its verb (`view`, `list-children`, `comment`, `transition`, `close`) for `<transport>`. Never call a tracker any other way. `gh pr` commands belong to the code host and stay as written.
- **Transitions are opt-in.** Run `transition <ref> <key>` only when `tracker.status_map` has `<key>`. No map → no transitions, silently.
- **Promotion isn't this skill's job.** `branches.promotion` says how `<trunk>` reaches production. Work ends when the PR merges into `<pr_base>`.

## Flow

### Phase 0 — Load and detect state

1. Read `.ffflow/config.yaml` for level/stack, then resolve the branch model and tracker (above).
2. Load the task. Match the argument against the cartridge's `issue_ref` regex. No match → stop: name the configured backend and the ref form it takes. Otherwise run the cartridge's `view` verb for body and metadata.
3. Detect resume state by branch + PR:
   - **Branch exists, PR merged** → run Phase 7 if the issue is still open, then exit.
   - **Branch exists, PR open** → resume at Phase 5.
   - **Branch exists, no PR** → resume from where commits left off.
   - **No branch** → create from the trunk: `git fetch origin <trunk> && git checkout -b <branch> origin/<trunk>`. No `origin/<trunk>` → stop and ask; the repo probably needs `branches.trunk`.
4. Verify dependencies are complete (closed PRs / merged branches). If a dep is open, ask the user how to proceed.
5. If `tracker.status_map.in_progress` is set, run `transition <ref> in_progress`.

### Phase 1 — Read the spec

The task body cites a spec back-link. Open it:

- **L0/L1**: prose spec section. Read the surrounding context.
- **L2**: `.feature` Rule. Read the scenarios in scope.
- **L3**: RID list. Read those scenarios and their bound step definitions.

Re-read the task body once more after reading the spec. Confirm the chess move is still well-defined; if you have new questions, stop and ask the user.

### Phase 2 — TDD loop (delegated to `tdd-loop`)

Load `tdd-loop` as reference context. Walk the loop:

1. Write the test(s) that pin the new behavior. At L2+, this includes any new `.feature` content or scenarios.
2. Run them. They must fail (red). If they pass, the test is wrong or the behavior already exists.
3. Write the minimum code to make them pass.
4. Refactor under green.
5. Repeat per chunk.

Stack-specific commands come from the `stack` skill's cartridge matching `.ffflow/config.yaml stack:`.

**UI work (stack includes `typescript-ui`): the loop is component-first.** Load `component-driven-ui` as reference context. The ordering is a discipline, and at L2+ a gate: decompose the change into components → build each presentational component in isolation → write its story (a vignette per reasonable state) and component test as the "red" → green → assemble upward → **only then** write the container that wires it into the app. Do not import a component into app/container code until its story and test are green (the `ui` audit cartridge enforces this in Phase 4). The story's `play()` interaction test and the component unit test are the tests you write in step 1.

### Phase 3 — Spec update

Update the evergreen spec to reflect the new behavior. This commit goes in the same PR as the implementation.

- L0/L1: edit prose. Cross-reference the task issue in the spec section's footer.
- L2: update or add Rule / Scenarios in the `.feature` file.
- L3: write RID-tagged scenarios; ensure RID uniqueness via `/audit --type rid` (deferred until Phase 4).

### Phase 3a — Module CLAUDE.md

**Did this change create a new module?** If so, it needs a CLAUDE.md, in this PR, for the same reason the spec update ships here: an artifact that lands later usually doesn't land at all.

A "new module" is a directory that meets the `claude-md` cartridge's significance criteria — a top-level module dir, a new hexagonal layer, or a directory that this change pushed to ≥ 3 non-test files. Use those criteria; don't invent your own.

- **New significant module** → write its CLAUDE.md (Purpose · Responsibilities · Key files · Dependencies · Public interface). Populate from what you just built, not from placeholder headings.
- **Existing module whose CLAUDE.md you invalidated** — new public function, changed dependency direction, moved responsibility → update it.
- **Neither** → skip. Most tasks skip this phase, and that's fine.

Never treat adding a module CLAUDE.md as a new precedent to be flagged for the user. Hierarchical CLAUDE.md is an FFFlow invariant (§2.10) and it's stated in the project's own beliefs block. A repo that has only a root CLAUDE.md is behind on the convention, not defining one.

### Phase 4 — Gates

Run level-appropriate gates:

- **L0**: lint, format, tests.
- **L1**: above + `/audit --type claude-md` (if any docs changed).
- **L2**: above + `/audit --type spec` for files in scope + `/audit --type char-tests` if any characterization tests are pinned to this spec. **UI stacks:** + `/audit --type ui` (story presence, dependency rule, token conformance, no-unproven-app-import) + `just test-stories`.
- **L3**: full quality gates per `quality-gates`: structure / correctness / coverage / maintainability, including mutation testing for the touched scope. **UI stacks:** `/audit --type ui` blocking at full strictness (story-coverage threshold, token conformance) + optional visual regression.

If any gate fails after honest attempts, mark the PR as draft and surface the failures in the PR body.

### Phase 5 — Self-review

Invoke `self-review` skill. Walk its checklist against this PR's diff. In particular: every minor issue you noticed during implementation should be either **fixed in this PR** (`zero-tech-debt`'s 15-minute rule) or **deferred with a concrete TODO-with-trigger** (`yagni`). No bare TODOs, no vague triggers, no "future work" sections in the PR body.

### Phase 6 — PR

Honor the local-validation gate (above). Then:

```bash
gh pr create \
  --base <pr_base> \
  --title "<short title>" \
  --body "<body>"
```

PR body shape. The first line depends on the cartridge's `closes_keyword`:

- **`github-issues`:** compare `<pr_base>` to the repo default branch (`gh repo view --json defaultBranchRef -q .defaultBranchRef.name`). GitHub honors `Closes #<issue-id>` only on PRs into the default branch, so use it only then. If the base differs, replace the `Closes` line with a note so reviewers know the issue closes by hand (Phase 7):
  ```markdown
  > Note: this PR targets `<pr_base>`, not the default branch (`<default>`). GitHub will not auto-close #<issue-id>; it is closed explicitly after merge.
  ```
- **Any other backend:** `Issue: <ref>` (with its url, if it has one). Phase 7 closes it.

The rest of the body is the same everywhere:

```markdown
<first line per above, e.g. Closes #<issue-id>>

## Spec changes
- <file>: <one-line description>

## Implementation
- <file>: <one-line description>

## Tests
- <file>: <added / modified>
- Local result: <pass | fail | not-run + reason>

## Audit
- <auditor>: <pass | fail | n/a>
```

If draft (gates failing): prefix title with `[WIP]` and add `## Outstanding` section listing the open work.

After creating the PR, **post a one-line summary in the session** per the PR-checkpoint protocol:

```
created PR #<n> — task-<id>: <title> (draft=<bool>)
```

Then, if `tracker.status_map.in_review` is set, run `transition <ref> in_review`.

### Phase 7 — Post-merge (after the human merges)

Runs only once the user confirms the PR merged. Confirm the merge and its base, then check the issue with the cartridge's `view` verb:

```bash
gh pr view <pr> --json baseRefName,state
```

If the issue is still open (always the case on GitHub when the base isn't the default branch, and usually on other backends), run the cartridge's `close` verb with the comment `Landed in PR #<pr> (merged into <pr_base>).` `close` lands it in `tracker.status_map.done` when that's set; on the markdown backend it sets `**Status:** done`.

## Idempotency

- Re-running on a branch with an open PR resumes at the PR step — checks state, refreshes body if spec/test summary changed, no-ops if already current.
- Commits are atomic per chunk. Mid-loop interruptions resume cleanly because the previous chunk is already on the branch.

## Friction addressed

- PR-author archaeology after long autonomous runs (PR body cites issue, spec, tests).
- Specs falling behind code (single-PR spec+code).
- PRs shipped without local repro (local-validation gate).
- Plan Mode misfires inside execution flows.
- Runaway autonomous loops (PR-checkpoint protocol).

## Anti-patterns

- Don't push a PR without spec changes if the task said the spec should change.
- Don't move past Phase 2 if tests aren't actually red first — that means the test is wrong.
- Don't merge yourself. The human merges (or `autopilot` does, with explicit authorization).
- Don't refactor outside the scope of the task. Refactor opportunities → file a `refactor`-driven plan, not in this PR.
- Don't change spec sections outside the task's scope. If you notice drift, file an audit finding.

## Edge cases

- **Spec back-link missing from task body**: capture wasn't clean. Stop and ask the user — fix the issue, don't proceed.
- **Tests already pass at Phase 2 red step**: behavior already exists somewhere. Investigate. Either the task is a no-op (delete the issue), or there's a duplication problem.
- **Gates fail repeatedly with the same error**: stop, surface to user. Do not self-loop indefinitely.

## Quality checks before PR

- [ ] Task issue read; spec back-link followed.
- [ ] Tests written, ran red, then green.
- [ ] Spec updated in the same branch.
- [ ] Local-validation gate honored (either passed or explained).
- [ ] Level-appropriate audits ran.
- [ ] `self-review` clean.
- [ ] PR body cites issue, spec changes, tests.
- [ ] PR body says up front when the base isn't the default branch (no `Closes` auto-close).
- [ ] Every tracker call went through a cartridge verb.
