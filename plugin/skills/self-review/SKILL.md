---
name: self-review
description: Pre-PR self-review checklist — spec correctness, implementation quality, test coverage, audit pass. Level-aware. Also the reviewer port — optional blind, adversarial and refuter subagent reviewers set by `review:` in .ffflow/config.yaml.
---

# self-review

## Purpose

Review your own diff with fresh eyes before pushing the PR. Catch the obvious problems before another human (or a CI gate) does.

Loaded by `work-issue` at Phase 5 and by `work-epic`'s review subagent (Step 3c). Both call it through the [reviewer port](#reviewer-port), which by default runs only this checklist.

## Inputs

- The current branch's diff against base (`git diff <base>...HEAD`).
- `.ffflow/config.yaml` — read for level and the optional `review:` block.
- The task issue body (for spec back-link and acceptance criteria).

## Outputs

- Either:
  - A green report (PR is ready), with a verification summary that goes in the PR body.
  - A red report listing concrete issues to fix. Return to `work-issue`'s relevant phase.

## At a glance — what scales with level

| Phase | L0 | L1 | L2 | L3 |
|---|---|---|---|---|
| **Spec review** | Re-read prose section | + hexagonal layer notes | Re-read Rule + scenarios; check annotations | + RID coverage, property-test ranges |
| **Code review** | Clarity / correctness / maintainability / hygiene / tech-debt discipline | + port/adapter cleanliness | + step definitions bound | + complexity within budget, no 0% mutation funcs |
| **Verification** | lint + format + tests + coverage + `/audit --type tech-debt` clean | + `/audit --type claude-md` clean | + `/audit --type spec` + `/audit --type char-tests` | + full `quality-gates`, mutation score |
| **UI review** (UI stacks only) | Presentational/container split; no data in components | + stories for key states; token-driven styling | + `/audit --type ui` clean; no unproven app import | + story-coverage + token conformance gated |

The phase ordering is the same at every level; the checklist scales.

## Three phases, in order

### Phase 1 — Spec review

The spec comes first. Wrong specs produce wrong code that passes wrong tests.

Open the spec sections this PR touches:

- **L0/L1**: prose spec. Re-read the affected section. Does it match what the code actually does?
- **L2**: `.feature` file Rule(s). Are scenarios complete? Missing edge cases? Readable to a non-developer?
- **L3**: above + RID tags present, traceable, unique. Property-based scenarios cover the right input space?

**Ask:** would a product owner accept this spec content as the definition of done?

### Phase 2 — Code review

Review as if someone else wrote it.

**Clarity**
- Names descriptive. Logic obvious.
- Comments only where the *why* is non-obvious. No comments restating *what* the code does.
- Would this make sense to someone unfamiliar?

**Correctness**
- Edge cases handled or explicitly out-of-scope.
- Error paths covered.
- Adapter boundaries clean — no domain logic leaking into adapters (L1+).

**Maintainability**
- Single responsibility per function.
- No duplication beyond the rule of three.
- Future changes easy.

**Hygiene**
- No leftover `console.log` / `print` / debug.
- No commented-out code.
- No magic numbers, no hardcoded values that should be config.

**View-layer purity (UI stacks — `typescript-ui`; see `component-driven-ui`)**
- Presentational components take props and emit events — no fetch, store access, or app-model types in their props.
- New components have stories covering their *reasonable states* (empty/loading/error/populated/edge/overflow), not just the happy path.
- No component imported into app/container code without a green story **and** test (the ordering rule).
- Styling comes from design tokens — no raw hex/px bypassing the language.
- At L2+, confirm `/audit --type ui` is clean and `just test-stories` passes.

**Review-time discipline (`zero-tech-debt` + `yagni`)**

Every minor issue you noticed during review is in one of three states. There is no fourth.

- **Fixed in this PR.** If a fix was <15 min and uncontroversial (`zero-tech-debt`'s 15-minute rule), it's already in your diff.
- **TODO-with-trigger** in the code. If you deferred, the comment includes a concrete inflection (`# TODO(re-evaluate when <trigger>): <action>`). Vague triggers (`eventually`, `someday`, `when we have time`) are forbidden — see `yagni`.
- **Blocker.** If something has to change before merge, that's not deferral; it's the gating decision.

What's *not* allowed: "we should..." / "consider..." comments, bare `# TODO`s, "future work" sections in the PR body. Anything in those shapes is a self-review fail; fix or trigger before marking ready.

The `/fff:audit --type tech-debt` cartridge enforces this project-wide. Self-review is the per-PR enforcement.

### Phase 3 — Verification

Run gates per level.

- **L0**: lint + format + tests pass. Coverage threshold met (if configured). `/audit --type tech-debt` clean (no bare TODOs, no vague triggers).
- **L1**: above + `/audit --type claude-md` clean on touched docs.
- **L2**: above + `/audit --type spec` clean on touched specs + `/audit --type char-tests` clean if any characterization tests are pinned to this spec.
- **L3**: full `quality-gates` pass: structure / correctness / coverage / maintainability. Mutation testing for touched scope ≥ threshold.
- **Any level**: `just check-architecture` and `just check-docs` pass, if the project has those recipes. Mechanical checks block wherever they're configured (`audit` §Mechanical checks).

If any gate fails, fix or explain. Don't mark ready with known failures.

## Output: verification summary

Goes in the PR body (`work-issue` Phase 6 picks this up). Shape:

```markdown
## Verification (self-review)

- Spec sections reviewed: <list>
- Tests added: <count> new, <count> modified
- Coverage: <line%> line, <branch%> branch
- Audits run:
  - claude-md: <pass | n/a>
  - spec: <pass | n/a>
  - <others per level>
- Mutation score (L3 only): <score%>
```

## Outcome

**Pass** → mark PR ready (or keep draft if other gates still pending). Verification summary included.

**Fail** → fix the issue. Do not mark ready with known problems. Return to `work-issue`'s relevant phase and iterate.

## Reviewer port

Which reviewers run before a PR opens, and which must pass. `work-issue` (Phase 5) and `work-epic` (Step 3c) call this section; they don't pick reviewers themselves.

### Config

| Key | Default | Meaning |
|---|---|---|
| `review.reviewers` | `[self]` | Reviewers to run, from `self`, `blind`, `adversarial`, `refuter`. Run order is fixed: `self`, `blind`, `adversarial`, then `refuter`. |
| `review.required` | every listed reviewer | Reviewers whose findings block the PR. Findings from the others go in the PR body. `refuter` gives no verdict, so listing it here does nothing. |
| `review.adversarial.count` | `2` | How many `adversarial` subagents run. |
| `review.followup.resolve_threads` | `false` | Whether `--followup` resolves the threads it fixed (`work-issue` §Follow-up mode). |

No `review:` block means today's behavior exactly: `work-issue` runs this checklist itself, and `work-epic` runs it in one fresh review subagent per task. When the block is set, print one line before reviewing, for example:

```
review: reviewers=self,blind,adversarial×2,refuter required=self,blind (from .ffflow/config.yaml)
```

An unknown reviewer name → stop and say so. Don't guess.

**Cost, per review cycle and per task:** `self` adds 0 subagents in `work-issue` (the implementer runs it) and 0 in `work-epic` (it's the review subagent that already exists); `blind` +1; `adversarial` +`count` (2 by default); `refuter` +1. The full set with defaults adds 4 subagents to every cycle. `work-epic` multiplies that by its task count.

### Reviewers

#### self

This skill's three phases above, against the whole diff. In `work-epic` it runs in the review subagent, never the implementer.

#### blind

One fresh subagent. Give it only:

- the diff (`git diff <start>...HEAD`, not `git log`: commit messages carry the implementer's reasoning),
- the spec sections the task cites,
- the task's acceptance criteria, from the cartridge's `view` verb.

Don't give it the implementer's summary, the plan, the conversation, or why anything was done. It may read the repository. Ask: does this diff meet the spec and every acceptance criterion, and what does it get wrong? It runs no gates; `self` does that.

#### adversarial

`review.adversarial.count` fresh subagents, each with the same inputs as `blind`. Each is told: *find one concrete failure scenario* (an input or state, the steps, the expected result, the actual result, `file:line`). Give each a different angle so they don't duplicate each other, in this order: inputs and edge cases; state, ordering and error paths; trust boundaries and security; callers and integration with existing code. Wrap around past four. "No failure found" is an allowed answer, with what was tried. An invented scenario isn't.

#### refuter

One fresh subagent, run last, given every finding from the other reviewers plus the diff, spec and acceptance criteria. For each finding it tries to disprove it with evidence: a test that passes for the claimed scenario, the code path that handles it, the spec text that permits it. Verdicts:

- **refuted**: evidence attached. The finding is dropped.
- **stands**: it couldn't disprove the finding.
- **unclear**: treated as **stands**.

The refuter may run tests and write scratch tests outside the repository. It must leave the working tree as it found it (`git status` clean) and never commit. Without `refuter`, every finding stands.

### Findings

Every subagent reviewer returns findings in one shape, so the refuter and the PR body can use them:

```
- id: B1                      # reviewer initial + number: S, B, A1-1, A2-1…
  reviewer: blind
  file: src/auth/signup.py:42
  claim: <what is wrong>
  evidence: <scenario, failing input, or spec line>
```

### Verdict

After the refuter (if any), each finding that stands is either:

- **fixed**: the implementer changes code, spec and tests under the level's discipline, then reruns the gates, or
- **answered**: a written reason it isn't changed, citing evidence (a test, spec text, a code path). "Out of scope" needs the task's out-of-scope line.

A required reviewer passes when each of its standing findings is fixed or answered. Any finding still open → the PR doesn't open. A cycle of fixes reruns only the reviewers whose findings were fixed, plus the refuter on their new findings. The caller's cycle cap applies (3 in `work-epic`). Optional reviewers never block. Their standing findings, fixed or not, go in the PR body.

If you can't spawn subagents (for example, you are already a subagent without that tool), a required subagent reviewer can't run. Stop and say so, or hand off as `work-fanout` describes. Never play a blind, adversarial or refuter reviewer in your own context: it has seen the reasoning it is meant not to see.

### Output: review section

Added to the PR body after the verification summary, only when `review:` is set:

```markdown
## Review

- Reviewers: self ✓, blind ✓, adversarial×2 ✓, refuter (required: self, blind)
- Refuted and dropped: <n> (<ids>)
- Answered, not changed:
  - B2 `src/x.py:10` — <claim>. Answer: <reason + evidence>
- Optional findings:
  - A2-1 `src/y.py:88` — <claim> (<fixed | not fixed>)
```

## Anti-patterns

- Reviewing only the diff — forgetting to consider the spec change.
- Reviewing only the spec — assuming the implementation matches.
- Marking ready with "I'll fix it in a follow-up" — that's a PR-author archaeology hazard.
- Skipping Phase 3 because "tests passed when I wrote them." Re-run.
- Briefing a `blind` or `adversarial` reviewer with the implementer's summary. That makes it a second self-review.
- Answering a finding away without evidence. An answer is a claim the reviewer could check.
