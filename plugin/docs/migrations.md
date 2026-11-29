# Migration ledger

The machine-readable half of [`CHANGELOG.md`](../../CHANGELOG.md). `/fff:upgrade-ffflow` reads **this** file, not the changelog.

## What belongs here

Only **repo-affecting** changes: releases that change what a project's own files should look like. A change is repo-affecting if, after upgrading the plugin, an existing project would be *wrong* or *incomplete* until something in it changes.

| Change | Repo-affecting? |
|---|---|
| New skill that reads existing artifacts | ❌ — nothing in the repo needs to change |
| New invariant that requires a new artifact | ✅ |
| New config field | ✅ |
| Changed default template | ✅ (existing generated files now differ from the template) |
| Bug fix in a skill's own logic | ❌ |
| New stack cartridge | ❌ (opt-in; only affects projects that choose it) |
| Renamed config field / skill / recipe | ✅ (and it's a major bump) |

When in doubt, ask: *"If I upgrade the plugin and change nothing in my repo, is my repo now inconsistent with FFFlow?"* Yes → it needs an entry.

## Entry schema

Each entry is one repo-affecting change. Entries are ordered oldest-first within a version, and versions oldest-first in the file.

```yaml
- id: example-entry-id                 # stable, unique across all versions; never reused or renamed
  version: 0.4.0                       # version that introduced the change
  title: Human-readable one-liner
  applies_when: always                 # always | a condition on .ffflow/config.yaml or repo state
  severity: high                       # high | medium | low — drives ordering and default selection
  detect: |                            # how to tell if this repo ALREADY has the change
    Prose or shell describing the check. MUST be decidable by reading the repo,
    never by trusting the version stamp.
  remediate: |                         # what to do when detect says "missing"
    What upgrade-ffflow should do. Delegate to an existing skill wherever one owns the artifact.
  autonomous: true                     # safe to apply without asking? (false → always confirm)
```

**`detect` must never consult `ffflow_version`.** The stamp is a hint for ordering and reporting; detection is always evidence-based against the repo itself. That is what makes duck-typing an unstamped repo work, and what makes the ledger self-correcting when a repo was hand-edited.

---

## Ledger

### 0.1.0 — initial release

```yaml
- id: ffflow-config
  version: 0.1.0
  title: .ffflow/config.yaml exists
  applies_when: always
  severity: high
  detect: |
    `.ffflow/config.yaml` exists and parses as YAML with a `level:` key.
  remediate: |
    The project is not on FFFlow at all. Do not upgrade — stop and direct the
    user to `/fff:adopt-ffflow`. upgrade-ffflow reconciles adopted projects;
    it does not adopt them.
  autonomous: false
```

### 0.2.0 — specdrive is language-agnostic

```yaml
- id: l3-unlocked-all-stacks
  version: 0.2.0
  title: L3 available on Python / Java / Rust
  applies_when: config.stack in [python, java, rust, polyglot]
  severity: low
  detect: |
    Nothing in the repo records the old cap, so this is an informational entry
    rather than a remediation. Consider it "present" if config.level is already
    L3, or if the user has never expressed interest in raising the level.
  remediate: |
    Inform only — do not change the level. Tell the user that L3 is available on
    their stack (it was incorrectly capped at L2 before 0.2.0) and that raising it
    is a deliberate methodology choice made via `/fff:init-ffflow`.
  autonomous: true
```

### 0.2.1 — per-language justfile cartridges

```yaml
- id: justfile-baseline-recipes
  version: 0.2.1
  title: Justfile implements the baseline recipe set
  applies_when: a justfile exists at the project root
  severity: medium
  detect: |
    The root `justfile` defines the baseline recipes named in the `justfile`
    skill (test, lint, format, check-all, and the stack's own additions).
    Missing recipes = gap. No justfile at all = not applicable (the project
    opted out; do not install one during an upgrade).
  remediate: |
    Delegate to `/fff:stack-init`, which owns justfile generation and is
    idempotent and non-destructive. Report which recipes were missing.
  autonomous: false
```

### 0.3.0 — view-layer purity

```yaml
- id: ui-view-layer-purity
  version: 0.3.0
  title: View-layer-purity structure adopted for UI projects
  applies_when: config.stack == typescript-ui, OR repo has UI signals (react, react-dom, lit, @awesome.me/webawesome, vue, svelte, @storybook/*, .storybook/)
  severity: medium
  detect: |
    Three things together: (1) `.ffflow/stack.yaml` sets `extends: typescript-ui`
    with a `ui_baseline` dimension; (2) a `.storybook/` directory exists;
    (3) a design-token layer exists. Any missing = gap.

    A project with UI signals but `stack: typescript` (not `typescript-ui`) is
    the common pre-0.3.0 shape — flag it, since switching stacks is a
    methodology decision the user must make.
  remediate: |
    Delegate to `/fff:adopt-ffflow --ui` (optionally `--lane react|web-components`),
    which is the purpose-built retrofit verb for exactly this migration.
  autonomous: false
```

### 0.4.0 — beliefs, hierarchy, and version stamping

```yaml
- id: version-stamp
  version: 0.4.0
  title: .ffflow/config.yaml carries ffflow_version
  applies_when: always
  severity: high
  detect: |
    `.ffflow/config.yaml` has an `ffflow_version:` key.
  remediate: |
    Write `ffflow_version` and `ffflow_upgraded`. This is the LAST step of any
    upgrade run — never stamp before the other remediations have been applied or
    explicitly declined, or the repo claims a version it hasn't reached.
  autonomous: true

- id: beliefs-block
  version: 0.4.0
  title: Managed beliefs block in root CLAUDE.md
  applies_when: always
  severity: high
  detect: |
    Root `CLAUDE.md` contains a matched pair of `<!-- ffflow:beliefs ... -->` and
    `<!-- ffflow:beliefs end -->` markers. If present, compare the version in the
    opening marker to the version in `init-ffflow`'s canonical marker (the release
    that last changed the block's text, not the plugin version) — older = stale,
    needs refresh.
    An unmatched or malformed marker pair is a gap, not an error: rewrite it whole.
  remediate: |
    Write or refresh the block per the canonical text in the `init-ffflow` skill.
    Replace ONLY the bytes between the markers. If no markers exist, insert the
    block after the root file's opening purpose/overview section and before the
    first deep-detail section — high enough to be read, not so high it displaces
    the file's own introduction.
  autonomous: true

- id: hierarchical-claude-md
  version: 0.4.0
  title: Significant modules carry their own CLAUDE.md
  applies_when: always
  severity: high
  detect: |
    Run the `claude-md` audit cartridge's coverage scan (§1 of that cartridge).
    Any significant directory without a CLAUDE.md is a gap. Reuse the cartridge's
    significance criteria verbatim — do not reimplement them here.
  remediate: |
    Do NOT generate the files here. Delegate to
    `/fff:audit --type claude-md --fix`, which owns CLAUDE.md coverage,
    templates, and generation. Report the gap count and hand off.

    This entry is the reason 0.4.0 exists: a repo can be years into FFFlow and
    still have exactly one CLAUDE.md, because coverage was only ever an audit
    finding and never a stated belief.
  autonomous: false

- id: uncommit-session-notes
  version: 0.4.0
  title: Session notes and decision logs are not committed
  applies_when: always
  severity: high
  detect: |
    Any of these tracked by git (`git ls-files`):
      - `.ffflow/notes/**`
      - a `notetoself-*.md` anywhere in the tree
      - a decision log written by `/fff:autopilot --decision-log` to a repo path
    Tracked = gap. Present-but-gitignored = fine, that's the intended end state.
  remediate: |
    For each tracked file: `git rm --cached <path>` (keep the working copy —
    it's someone's session state and may still be in use), then add the pattern
    to `.gitignore`.

    Before removing, SHOW the user the file list and ask. A note may contain
    content that belongs to the project — if so, promote that content into the
    spec, an issue, or a module CLAUDE.md first, then untrack the note.

    Never delete the working copy, and never untrack without confirmation:
    someone may be mid-handoff.

    Cause: pre-0.4.0 `notetoself` advised copying notes into `.ffflow/notes/`
    for durability past /tmp cleanup, contradicting its own state table. That
    advice is gone; this entry cleans up after it.
  autonomous: false

- id: root-conventions-hierarchy
  version: 0.4.0
  title: Root CLAUDE.md Conventions block names the hierarchy rule
  applies_when: root CLAUDE.md has a Conventions section
  severity: low
  detect: |
    The Conventions section mentions per-module / hierarchical CLAUDE.md.
    Largely subsumed by `beliefs-block` — this entry catches projects whose
    Conventions section is hand-maintained outside the managed markers.
  remediate: |
    Suggest (do not auto-write) adding a hierarchy bullet to the human-owned
    Conventions section, or point out that the beliefs block already covers it
    and the Conventions duplicate can be trimmed.
  autonomous: false
```

### 0.4.1 — audit.yaml is written by auditors only

```yaml
- id: work-issue-no-self-stamp
  version: 0.4.1
  title: work-issue no longer instructs agents to stamp audit.yaml
  applies_when: always
  severity: high
  detect: |
    Two things to check:
    1. Does `.ffflow/audit.yaml` exist with commits recorded in it? For each
       recorded `last_pass_commit` (or equivalent per-file stamp), check
       whether that commit's message/diff looks like an ordinary feature/fix
       PR rather than an `/fff:audit` run (no audit report in the PR body, and
       the changed files are the stamped files themselves, not audit tooling).
       Any such commit is a self-certifying stamp — evidence nobody but the
       author validated it.
    2. This is a doc/instruction bug, not a schema change — there is nothing
       to detect in `.ffflow/config.yaml` or skill files themselves once the
       plugin is updated. The gap lives entirely in `audit.yaml`'s *content*,
       written under the old (pre-0.4.1) `work-issue` instruction.
  remediate: |
    Do not silently rewrite the file. Self-certifying stamps mean the recorded
    `validated_at` / `last_pass_commit` for those files is unreliable — the
    file was likely edited by ordinary work after being stamped, or the stamp
    itself was never backed by an actual audit run.

    Show the user the list of suspect entries and recommend running
    `/fff:audit --type <affected>` to re-validate for real and overwrite the
    bogus stamps with a genuine one. Do not hand-edit `audit.yaml` yourself —
    only an auditor cartridge writes that file.

    Cause: pre-0.4.1 `work-issue` (`SKILL.md` Outputs list) told agents to
    update `.ffflow/audit.yaml` "if any audited file is touched." That
    inverted the file's meaning — a stamp is supposed to mean an auditor
    validated the file, not that its own editor touched it. Fixed by removing
    the line and stating the invariant explicitly in `audit/SKILL.md`:
    "audit.yaml is written by auditors only. An editor never stamps its own
    work." The one sanctioned exception is `characterize`, which registers
    `characterized: true` for spec entries it just wrote — an auditor-shaped
    act, not self-certification of a code change.
  autonomous: false
```

### 0.4.3 — repo moved to zerotechdebt/ffflow

```yaml
- id: ffflow-repo-url
  version: 0.4.3
  title: Root CLAUDE.md links FFFlow at github.com/zerotechdebt/ffflow
  applies_when: root CLAUDE.md exists
  severity: low
  detect: |
    Search root `CLAUDE.md` for either old FFFlow repo URL:
      - `github.com/bryonjacob/ffflow-plugin` (never existed — a 404)
      - `github.com/bryonjacob/ffflow` (redirects, but stale)
    e.g. `grep -nE 'github\.com/bryonjacob/ffflow(-plugin)?\b' CLAUDE.md`.
    Any hit = gap. No hits = present. Do not touch other `bryonjacob/*`
    repos (e.g. `bryonjacob/specdrive` is a separate project that did not move).
  remediate: |
    Hits inside the `<!-- ffflow:beliefs ... -->` markers: refresh the block
    from the canonical text in `init-ffflow` (the same remediation as
    `beliefs-block`; if that entry already ran this upgrade, this is already
    done). Replace only bytes between the markers.

    Hits outside the markers are human-owned: show each line and offer to
    replace the URL with `https://github.com/zerotechdebt/ffflow`. Apply only
    on confirmation.

    Cause: pre-0.4.3 `init-ffflow` stamped `https://github.com/bryonjacob/ffflow-plugin`,
    a URL that never existed. The repo then moved from `bryonjacob/ffflow` to
    `zerotechdebt/ffflow`; the canonical block now links there.
  autonomous: true
```

### 0.4.4 — gates check, CI calls recipes, refreshed TypeScript/UI toolchain

Ordered so prerequisites come first: the hook and CI entries call recipes that `check-only-recipes` adds.

```yaml
- id: check-only-recipes
  version: 0.4.4
  title: Justfile has format-check and lint-check, and check-all calls them
  applies_when: a justfile exists at the project root
  severity: high
  detect: |
    The root `justfile` (and, for polyglot, each subproject's) defines both
    `format-check` and `lint-check`, and `check-all`'s dependencies contain no
    bare `format` or `lint` (e.g. `grep -nE '^check-all:.*\b(format|lint)( |$)' justfile`
    finds nothing). Missing recipe, or check-all still on the fixers = gap.
  remediate: |
    Delegate to `/fff:stack-init`, which owns justfile generation and merges
    without overwriting custom recipes. It adds `format-check` and `lint-check`
    from the stack cartridge (TypeScript: `prettier --check .`, `eslint . --max-warnings 0`;
    Python: `ruff format --check .`, `ruff check .`; Rust: `cargo fmt --all -- --check`,
    clippy; Java: `spotless:check`, `spotbugs:check`) and rewrites check-all's
    dependencies to `format-check lint-check typecheck coverage …`. Tell the user
    `just check-all` no longer fixes files: run `just format lint` for that.

    Cause: pre-0.4.4 the baseline had only the fixers, and check-all ran them, so
    every gate that called check-all rewrote files instead of checking them.
  autonomous: false

- id: pre-commit-check-only
  version: 0.4.4
  title: Git hooks call check-only recipes
  applies_when: any of .git/hooks/pre-commit, .githooks/pre-commit, .pre-commit-config.yaml exists
  severity: high
  detect: |
    No hook file calls a fixing recipe:
    `grep -nE 'just (format|lint)($|[^-])' .git/hooks/pre-commit .githooks/pre-commit .pre-commit-config.yaml 2>/dev/null`
    finds nothing (in `.pre-commit-config.yaml` this covers both `entry:` and
    `name:` lines). Any hit = gap.
  remediate: |
    Requires `check-only-recipes` first (the recipes must exist). Replace
    `just format` with `just format-check` and `just lint` with `just lint-check`
    in each hook, per the `git-hooks` skill; rename pre-commit-framework hook ids
    to `ffflow-format-check` / `ffflow-lint-check`. Leave other hook content alone.

    Cause: pre-0.4.4 `git-hooks` ran `just format` and `just lint` in pre-commit.
    They rewrite files after staging, so the commit landed unformatted, the fix
    sat unstaged, and CI's format check failed on a commit the hook passed.
  autonomous: true

- id: ts-eslint-complexity-in-config
  version: 0.4.4
  title: TypeScript complexity limit lives in the ESLint config, not a CLI flag
  applies_when: config.stack in [typescript, typescript-ui], or a polyglot subproject with either stack
  severity: high
  detect: |
    Two checks. (1) `grep -n -- '--max-complexity' justfile` finds nothing.
    (2) The ESLint flat config (`eslint.config.{js,mjs,cjs,ts}`) sets a
    `complexity` rule. A hit on (1), or no rule in (2) = gap.
  remediate: |
    Remove `--max-complexity <n>` from the lint recipe(s). Add
    `complexity: ['error', <complexity_limit>]` (default 10; `.ffflow/stack.yaml`
    may override) to the ESLint config, following the cartridge's
    `typescript-templates/eslint.config.mjs`. If there is no flat config, offer
    to write that template. Adding the rule can surface new lint errors: run
    `just lint-check` and show the user the result.

    Cause: pre-0.4.4 the typescript cartridge's lint recipe passed
    `--max-complexity 10`, which is not an ESLint option. ESLint exits with
    "Invalid option", so `just lint` and `just check-all` failed on every project.
  autonomous: false

- id: ts-vitest-projects-by-name
  version: 0.4.4
  title: Vitest test/coverage recipes select projects by name, not by path
  applies_when: config.stack in [typescript, typescript-ui], or a polyglot subproject with either stack
  severity: medium
  detect: |
    The `test` and `coverage` recipes pass no path filter to `vitest run`
    (`grep -nE 'vitest run (tests|specs)/?( |$)' justfile` finds nothing), the
    vitest config names its projects (`name: 'unit'`, plus `browser` on
    typescript-ui and `spec` at L2+), and coverage thresholds are passed as
    `--coverage.thresholds.lines` (not `--coverage.lines`). Any miss = gap.
    On typescript-ui, a path filter means component tests under
    `src/components/` never ran or counted toward coverage: report it as high.
  remediate: |
    Named projects need Vitest 3.2+; if the project is older, raise that with
    the user first (the refreshed templates use Vitest 5). Then: name the
    projects in `vitest.config.ts` per the cartridge templates; add
    `unit_projects := "--project unit"` (typescript-ui: `"--project unit --project browser"`)
    to the justfile; change `test`/`coverage` to `vitest run {{unit_projects}} …`
    and, at L2+, `spec-test`/`spec-coverage` to `vitest run --project spec …`.
    Replace `--coverage.lines=N` with `--coverage.thresholds.lines=N`. Keep the
    `_no_tests` guards. Run `just test` and `just coverage` and show the result:
    newly counted component tests can move coverage.

    Cause: pre-0.4.4 recipes ran `vitest run tests`, which filters out every
    project whose files aren't under `tests/`, and passed `--coverage.lines`,
    which current Vitest ignores (only the config's thresholds applied).
  autonomous: false

- id: ci-workflow-recipes
  version: 0.4.4
  title: FFFlow CI calls just recipes, with current setup actions and no fake audit command
  applies_when: .github/workflows/ffflow-ci.yml exists
  severity: high
  detect: |
    In `.github/workflows/ffflow-ci.yml`, any of these = gap:
      - `claude-code --ci`, or a `run: /fff:` step (neither is a real command)
      - `pnpm/action-setup@v[1-5]`, or a `version:` input on pnpm/action-setup
        while package.json has `packageManager`
      - `node-version` below 22 (Vitest 5 needs `^22.12 || >=24`)
      - no `extractions/setup-just` step
      - gate steps that run tools directly (`pnpm prettier`, `pnpm eslint`,
        `pnpm vitest`, `uv run ruff`, …) instead of `just <recipe>`
  remediate: |
    Delegate to `/fff:ci-gates`, which diffs the existing workflow against the
    level's template and asks before changing it. Requires `check-only-recipes`
    first (gates call `just format-check` / `just lint-check`). The audit gate
    becomes the documented stub; tell the user audits don't run in CI until a
    headless entry point exists, and that wiring one (for example
    anthropics/claude-code-action) is the project's own choice.

    Cause: pre-0.4.4 ci-gates ran `pnpm dlx claude-code --ci /audit --ci` (not
    a real invocation) and `/fff:audit --type ui --ci` as a shell step, pinned
    pnpm/action-setup@v3 with `version: 9` (conflicts with `packageManager`) and
    Node 20, and never installed `just`, so CI and hooks drifted.
  autonomous: false

- id: tier2-vulns-check-only
  version: 0.4.4
  title: vulns is check-only with a project-set threshold; fixing is vulns-fix
  applies_when: the justfile defines a `vulns` recipe
  severity: medium
  detect: |
    The `vulns` recipe body has no `--fix` and no `--severity-threshold`
    (pip-audit has no such option), and a `vulns-fix` recipe exists.
    TypeScript/Java: the severity comes from the `vulns_threshold` justfile
    variable rather than a hard-coded level. Any miss = gap.
  remediate: |
    Replace `vulns` and add `vulns-fix` from the stack's file under the
    `justfile` skill's `tier-2-security/`, and add the `vulns_threshold`
    variable line from `tier-2-security.md`. If the old recipe hard-coded a
    floor other than critical (e.g. `--audit-level high`, `-DfailBuildOnCVSS=7`),
    write that floor to `.ffflow/stack.yaml` as `vulns_threshold:` so behavior
    is preserved; otherwise leave the key absent (critical). Update the recipe
    comment to say what it really does. Check CI calls `just vulns`, not
    `vulns-fix`.

    Cause: pre-0.4.4 `vulns` ran the scanner with `--fix`, so the gate rewrote
    manifests and lockfiles, and gated only on critical with no way to set the
    floor.
  autonomous: false

- id: ui-vitest-setup
  version: 0.4.4
  title: typescript-ui component tests have a Vitest setup file and matching tsconfig
  applies_when: config.stack == typescript-ui
  severity: high
  detect: |
    All of: `vitest.setup.ts` exists and imports `@testing-library/jest-dom/vitest`
    (react lane: also registers `afterEach(cleanup)`); the browser project in
    the vitest config lists it in `setupFiles`; `@testing-library/jest-dom` is
    in devDependencies; tsconfig has `"jsx": "react-jsx"` (react lane) and
    jest-dom's matcher types. Any miss = gap.
  remediate: |
    Write `vitest.setup.ts` from the lane's template
    (`typescript-ui-templates/vitest.setup.ts.react` or `.wc`), add it to the
    browser project's `setupFiles`, add `@testing-library/jest-dom` to
    devDependencies, and merge the cartridge's tsconfig additions. Run
    `just test` and `just typecheck` and show the result.

    Cause: pre-0.4.4 typescript-ui shipped no setup file. Without Vitest
    globals, Testing Library can't auto-cleanup and jest-dom's matchers aren't
    registered, so the sample Button test failed out of the box.
  autonomous: false

- id: ui-toolchain-majors
  version: 0.4.4
  title: typescript-ui on Storybook 10, Vitest browser provider factory, no retired addons
  applies_when: config.stack == typescript-ui
  severity: medium
  detect: |
    Any of these = gap: `storybook` or `@storybook/*` below 9 in package.json;
    `@storybook/addon-essentials`, `@storybook/addon-interactions` or
    `@storybook/test-runner` in package.json or `.storybook/main.ts`; imports
    from `@storybook/test`; `provider: 'playwright'` (a string) in the vitest
    config; a `test-stories` recipe that calls `test-storybook`.
  remediate: |
    Inform, then offer; a major upgrade is the user's decision. Storybook's own
    migrator (`pnpm dlx storybook@latest upgrade`) handles most of the move.
    Then align with the cartridge templates: addons `addon-docs`, `addon-a11y`,
    `addon-vitest`; `storybook/test` imports; types from the framework package;
    a `storybook` Vitest project via `storybookTest()`; `provider: playwright()`
    from `@vitest/browser-playwright`; `test-stories` as
    `vitest run --project storybook`. React 18 → 19 is the app's call: mention
    it, don't do it here.

    Cause: pre-0.4.4 templates pinned React 18, Storybook 8.3, Vitest 2 and
    Vite 5, and listed addons Storybook 9 removed. New projects couldn't use
    them as written (Next.js 16, for one, requires React 19).
  autonomous: false

- id: rid-uniqueness-test-files
  version: 0.4.4
  title: RID uniqueness holds across test files, not only .feature
  applies_when: config.level == L3
  severity: high
  detect: |
    Run the widened S2 scan from the `audit` skill's `rid` cartridge (§2a):
    every `@RID-…` token across `.feature` files and test sources
    (`*.test.ts`, `*.spec.ts`, `*.contract.ts`, `test_*.py`, `*Test.java`, …).
    Any token tagged in two places = gap. A project-owned RID script that scans
    only `.feature` is also a gap.
  remediate: |
    Delegate to `/fff:audit --type rid`, which reports each collision. Resolving
    one means giving one site a new RID or a sub-RID (`-001b`) per
    `rid-traceability`. RIDs are immutable once assigned, so the user picks
    which site keeps the original. Never renumber silently. If the project has
    its own RID script, point out the file kinds it skips.

    Cause: pre-0.4.4 `rid-traceability` framed RIDs as scenario tags only, so a
    `.feature`-only uniqueness scan passed projects with collisions between test
    files (reported downstream as two `.test.ts` files sharing two RIDs).
  autonomous: false

- id: markdown-task-paths-per-phase
  version: 0.4.4
  title: Markdown capture numbers tasks per phase under phase-P/ directories
  applies_when: config.capture == markdown and a docs/tasks/<slug>/ capture spans more than one phase
  severity: low
  detect: |
    Informational. A capture is on the old layout if `docs/tasks/<slug>/` has
    `EPIC-phase-N.md` files and flat `task-N.md` files numbered across phases.
    Consider it "present" if every multi-phase capture uses
    `docs/tasks/<slug>/phase-P/task-N.md`, or the old ones are fully shipped
    or archived.
  remediate: |
    Inform only — do not move files. In-flight captures keep working (their
    `captured.json` maps them), and moving task files mid-flight breaks links
    and branch names. New captures use the phase layout. Offer to re-lay out
    a capture only if the user asks and no work on it has started.

    Cause: pre-0.4.4 the markdown cartridge numbered tasks across phases while
    the protocol (and the `T<N>` title ordinal) numbers them per phase, so a
    phase-2 task could be file `task-3` but title `T1`.
  autonomous: true
```

### 0.5.0 — ports: branch model, tracker protocol, test tiers, compliance, mechanical checks

Ordered so prerequisites come first: the hook and CI entry calls recipes that `mechanical-audit-checks` adds, and `no-hardcoded-base` reads the `branches:` block that `branch-model-declared` proposes. Every new config key is optional; absent means 0.4.4 behavior.

```yaml
- id: branch-model-declared
  version: 0.5.0
  title: A repo whose trunk isn't main declares it in branches:
  applies_when: the default branch isn't main, or origin has an integ, integration, develop or dev branch
  severity: low
  detect: |
    `.ffflow/config.yaml` has a `branches:` block. Find the default branch with
    `gh repo view --json defaultBranchRef -q .defaultBranchRef.name` (or
    `git symbolic-ref --short refs/remotes/origin/HEAD`, stripping `origin/`) and
    integration branches with `git ls-remote --heads origin integ integration develop dev`.
    Default `main` and no integration branch = not applicable. Otherwise, no
    `branches:` block = gap.
  remediate: |
    Propose a `branches:` block per `init-ffflow`'s branch-model examples
    (`trunk`, `pr_base`, optional `promotion`) and ask the user to confirm the
    trunk. Never guess it: the trunk decides where every epic and issue branch
    starts and where every PR goes.

    Cause: pre-0.5.0 the work skills assumed `main`. From 0.5.0 they follow a
    declared trunk. Without a `branches:` block they keep 0.4.4 behavior
    (`work-issue` branches from the current HEAD, `work-epic` from
    `origin/main`), which misbranches on a repo whose trunk is something else.
  autonomous: false

- id: mechanical-audit-checks
  version: 0.5.0
  title: Justfile has check-architecture and check-docs, with the doc-staleness script vendored
  applies_when: a justfile exists at the project root
  severity: medium
  detect: |
    The root `justfile` defines `check-architecture` and `check-docs`, and
    `.ffflow/bin/doc_staleness.py` exists and matches the plugin's copy
    (`cmp -s .ffflow/bin/doc_staleness.py "${CLAUDE_PLUGIN_ROOT}/skills/audit/scripts/doc_staleness.py"`).
    A missing recipe, a missing script, or a script that differs = gap.
  remediate: |
    Delegate to `/fff:stack-init` §4d, which vendors the script (showing the diff
    and asking before replacing a copy that differs), adds `check-docs` from the
    `claude-md` audit cartridge and `check-architecture` from the `architecture`
    cartridge, and keeps any existing recipe of either name. `check-architecture`
    is a no-op until a layer-rules config exists; writing one is an architecture
    decision (`/fff:audit --type architecture`), not part of this upgrade.
    Tell the user to commit `.ffflow/bin/doc_staleness.py`.
  autonomous: false

- id: hooks-ci-mechanical-checks
  version: 0.5.0
  title: Pre-push hook and CI gate 1 run the mechanical checks
  applies_when: the justfile defines check-architecture or check-docs, and a pre-push hook or .github/workflows/ffflow-ci.yml exists
  severity: low
  detect: |
    For each hook file that exists (`.git/hooks/pre-push`, `.githooks/pre-push`,
    `.pre-commit-config.yaml`) and for `.github/workflows/ffflow-ci.yml`:
    `grep -nE 'check-architecture|check-docs'` finds both names. In the CI
    workflow, gate 1's checkout also sets `fetch-depth: 0` (check-docs reads
    history). Any miss = gap.
  remediate: |
    Requires `mechanical-audit-checks` first (the recipes must exist). Add the
    `has()`-guarded `just check-architecture` / `just check-docs` lines to the
    pre-push hook per the `git-hooks` skill (pre-commit framework: the
    `ffflow-check-architecture` and `ffflow-check-docs` hooks at
    `stages: [pre-push]`), and the two guarded gate-1 steps plus `fetch-depth: 0`
    per `ci-gates`. Leave other hook and workflow content alone.
  autonomous: true

- id: licenses-recipe
  version: 0.5.0
  title: Tier 2 licence check is named licenses, keeps a lic alias, and checks dependencies
  applies_when: the justfile defines a `lic` or `licenses` recipe
  severity: low
  detect: |
    The justfile defines a `licenses` recipe, and `lic` exists only as
    `alias lic := licenses`. On Java, the `licenses` body runs
    license-maven-plugin's `add-third-party` with `failOnBlacklist`, not
    `license:check`. A `lic` recipe with no `licenses`, or Java's
    `license:check` = gap.
  remediate: |
    Rename the `lic` recipe to `licenses` and add `alias lic := licenses`, so
    scripts that call `just lic` keep working. Take the body from the stack's
    file under the `justfile` skill's `tier-2-security/` (or delegate to
    `/fff:stack-init`). Check hooks and CI for `just lic` and offer to switch
    them to `just licenses`. Java: set `excludedLicenses` in the pom's
    license-maven-plugin configuration to match `compliance.licenses.deny`.

    CI: the 0.5.0 `gate-security` job and the merge workflow's `compliance`
    job call `just licenses`, `just secrets` and `just sbom`. A workflow with
    a bare `run: just licenses` or `run: just secrets` (no
    `just --summary | tr ' ' '\n' | grep -qx <recipe>` guard) = gap: on a
    justfile without the recipe, it fails every PR. Rewrite those steps to the
    guarded form in `ci-gates` (skip with a `::notice::` when the recipe is
    missing; `licenses` falls back to `lic`), or add the recipes first.

    Cause: pre-0.5.0 the recipe was `lic`, and Java's ran `license:check`, which
    on most setups checks source-file headers, not dependency licences.
  autonomous: false

- id: no-hardcoded-base
  version: 0.5.0
  title: Recipes and CI triggers read the base branch from branches:, not main
  applies_when: config.branches sets trunk or pr_base to something other than main
  severity: medium
  detect: |
    `grep -nE 'origin/main|--changed main|diff main' justfile` finds nothing, and
    the `branches:` triggers in `.github/workflows/ffflow-*.yml` name
    `branches.pr_base` / `branches.trunk`, not `main`. Any hit = gap.
  remediate: |
    Requires `branch-model-declared` first. Replace hard-coded bases in recipes
    with `_pr_base` (the `justfile` skill's Ports section) or the `affected`
    recipe, via `/fff:stack-init` §4e. Rewrite workflow triggers from `branches`
    via `/fff:ci-gates`, which shows the diff and asks.

    Cause: pre-0.5.0 templates hard-coded `main` (for example Tier 3
    `test-smart` diffed against `origin/main`), so on an `integ` trunk they
    compared against the wrong branch and CI didn't trigger on PRs into trunk.
  autonomous: false

- id: test-tiers-wiring
  version: 0.5.0
  title: With test_tiers set, the justfile, CI and nightly run the tiers and the full suite runs somewhere
  applies_when: config.test_tiers is set
  severity: high
  detect: |
    All of: the justfile defines `test-tier` and every recipe named under
    `test_tiers.tiers`; `ffflow-ci.yml` gate 2 runs `just test-tier pr`;
    `.github/workflows/ffflow-merge.yml` and `ffflow-nightly.yml` exist and run
    `just test-tier merge` / `just test-tier nightly` for each of `run.merge` /
    `run.nightly` that is set (and never call a `run` key the config lacks:
    `test-tier` fails in CI on an unconfigured tier); every tier appears in
    `run.merge` or `run.nightly` (or one is `all`). Any miss = gap. A tier that
    runs only `local` or `pr` is reported as high: that part of the suite runs nowhere.
  remediate: |
    Add `test-tier` via `/fff:stack-init` (§4e, from the `justfile` skill's
    `test-tiers` cartridge), then `/fff:ci-gates` for gate 2 and the merge and
    nightly workflows. If a tier runs nowhere after merge, ask the user where it
    should run (`nightly: all` is the simple answer); don't pick for them.
  autonomous: false

- id: optional-ports-available
  version: 0.5.0
  title: New optional ports (tracker, reviewers, fan-out, affected, compliance, deploy, runtime)
  applies_when: always
  severity: low
  detect: |
    Informational, like `l3-unlocked-all-stacks`. Consider it "present" if
    `.ffflow/config.yaml` sets any of `tracker`, `code_host`, `affected`,
    `review`, `fanout`, or `.ffflow/stack.yaml` sets any of `compliance`,
    `deploy`, `runtime`: the project already knows the ports exist.
  remediate: |
    Inform only — write nothing. Absent keys keep 0.4.4 behavior: for
    example, without `fanout.same_file`, `work-fanout` still flags tasks that
    plan to touch the same file and offers to serialize them, and only
    `fanout.same_file: serialize` does it automatically. List the keys in one
    line each, with the skill that documents them: `tracker.*` (`plan-capture`, Tracker protocol), `review.*`
    (`self-review`, Reviewer port), `fanout.same_file` (`work-fanout`),
    `affected.adapter` and `test_tiers` (`justfile`), `compliance.*`,
    `deploy.*`, `runtime.kind` (`justfile` tiers 2 and 3). `compliance.vulns_threshold`
    takes precedence over the top-level 0.4.4 `vulns_threshold`; don't move it.
  autonomous: true
```
