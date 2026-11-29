# Changelog

All notable changes to the **fff** plugin. Versions track `plugin/.claude-plugin/plugin.json`. The `ppp` plugin keeps its own [ppp/CHANGELOG.md](ppp/CHANGELOG.md).

This file is for humans. Its machine-readable sibling — [`plugin/docs/migrations.md`](plugin/docs/migrations.md) — is what `/fff:upgrade-ffflow` actually reads: same releases, but each entry carries a detection heuristic and a remediation for repo-affecting changes. **When a release changes what a project's files should look like, it needs an entry in both.**

The format is loosely [Keep a Changelog](https://keepachangelog.com/); versioning is [semver as defined in the root `CLAUDE.md`](CLAUDE.md#how-we-version).

> **Marketplace catalog** (`metadata.version` in `.claude-plugin/marketplace.json`): **0.5.0** (2026-10-13) adds `ppp` (ships at 0.2.0) and moves plugin versions out of the catalog entries into each plugin.json. `fff` unchanged at 0.4.2.

---

## [0.5.0] — 2026-11-10

### Added
- **`/fff:pipeline-status`: the delivery view after capture.** `plan-status` stops once a plan is captured; nothing showed every roadmap's progress at once. The new skill joins `docs/roadmap/<slug>/` (working tree, default ref, and branches with an open PR or citing epic) to the tracker's `ffflow-epic` and `epic-<N>` issues and open PRs, and reports each root, phase and epic as done, in progress, captured or not started, which phases are next by their `Depends on:` lines, epics with no plan root, and open issues outside every epic. Gaps in the trail (an epic with no `Roadmap:` link, a plan file citing an issue that isn't an epic, a root no ref holds) are reported as findings. `--format text` for people; JSON (`schema_version: 1`, documented in the skill) for visualization tools; `--format html` for a self-contained viewer (`viewer.html`, also usable standalone on any saved JSON); `--snapshot-out`/`--snapshot-in` to save and replay a view offline. Progress counts task issue state, not checklist ticks. Read-only; `github-issues` only for now. PRDs: ppp bundles (found by ppp's own rule, read directly with no dependency on the ppp plugin) appear above roadmaps with their negotiation state, outcomes, metrics, increments and planning items; a roadmap whose `Source:` points into a bundle links to it, and converged PRDs no roadmap cites are listed as ready for planning. **`/fff:pipeline-next`** says what to do next per roadmap, in two lanes that run side by side: build (review an open PR, finish the epic in progress, start an unblocked epic) and plan (the next phase without an epic, planned while earlier phases are built), each with its FFFlow command; the same `next_actions` lead the viewer's overview (project-wide, most urgent first, above one row per roadmap showing what it's on now) and each roadmap's page (above tabs for phases with their task issues, increments with what each contains and unlocks, and data gaps). Roadmaps and PRDs list done first, so what's upcoming sits at the bottom. References to other repositories are recognized: an epic citing another repository's roadmap shows under an external root, and a plan file's `Epic: owner/repo#N` is not mistaken for a local issue.

## [0.4.4] — 2026-11-29

Field fixes from projects running 0.4.3, plus a documented integration surface for tools that drive FFFlow.

### Added
- **[`plugin/docs/integration-surface.md`](plugin/docs/integration-surface.md): what tools that drive FFFlow may rely on.** FFFlow now has an unattended consumer: [fffactory](https://github.com/yaunder/fffactory) dispatches `ready` epics to `/fff:work-epic` on workers it provisions. The doc covers four things:
  - the plugin's distribution identity
  - the `.ffflow/config.yaml` adoption keys
  - how work is found on GitHub: the `ffflow-epic`, `ffflow-task` and `epic-<n>` labels, same-repo `Depends on #<n>` lines, and captured issues that need no laptop plan files
  - what `/fff:work-epic` guarantees: it works in the current checkout, uses one `epic/<n>` branch, opens a PR that references every task, and never merges

  It reserves the `ready` label for integrators. It names the conventions integrators must *not* parse, so FFFlow stays free to evolve them: title ordinals, the epic checklist, `## Working notes`, and commit and PR-title wording. It also lists integrator needs FFFlow hasn't adopted yet. The root versioning policy now names the doc, so a breaking change to its surface is a major bump. Scope reviewed with fffactory's maintainer on #7.

### Changed
- **`justfile`: recipe names are the interface; comments tell the truth.** The rule "Exact comments. Comment strings must match. Validation checks them." claimed a check no skill runs, and the default comments encode a default policy ("CRITICAL severity, fixable only", "GPL/LGPL/AGPL in prod deps") that a stricter project then had to mislabel. Names must still match. Every recipe carries a one-line comment saying what it does in this project; a cartridge's comment is only the default wording.
- **Justfile maturity has a home: `justfile_maturity: <0–4>` in `.ffflow/stack.yaml`** (absent means 0). The skills spoke of "maturity ≥ 2" without a key, so projects invented one. `stack-assess` checks tiers up to it; `stack-init upgrade <tier>` raises it.

### Fixed
- **`audit` claude-md: first registration reads the file.** It said to stamp an unregistered CLAUDE.md at HEAD without reading it, against the rule that a stamp means an auditor read the file. It now validates first.
- **`audit`: findings have a record.** Open findings go under their auditor's `findings:` list in `.ffflow/audit.yaml` (file, line, type, severity, status, found/fixed commits). The auditor closes a finding when a run no longer sees it. The refactor and tech-debt cartridges point there.
- **`audit`: stamps survive squash merges.** Stamp a commit that survives the merge; re-stamp after a squash or rebase; commit the record after the code it describes.
- **`audit` false positives.** tech-debt judges `later`/`eventually` by meaning, not word (time-order uses are not deferrals). claude-md drops its 5-line minimum, which contradicted "a 2-line CLAUDE.md beats none". refactor's hot-spot churn skips sweep commits (`hot_spot_sweep_share`, default 0.2). architecture lists type-only import cycles as informational, apart from runtime cycles.
- **`audit` architecture: point at existing layering rules.** `architecture.rules_from` names a spec or lint config that already states the layering; layer folders are the project's own. With no `architecture:` block, the auditor looks in the root CLAUDE.md, specs and lint config before reporting "no declared architecture".
- **Gates check; they don't fix.** The pre-commit hook ran `just format` and `just lint`, which rewrite files after staging. The commit landed unformatted, the fix sat unstaged, and CI's format check failed on a commit the hook had passed. `check-all` ran the same fixers, so pre-push had the same hole. The baseline now has check-only `format-check` and `lint-check` recipes in every stack cartridge (python, typescript, java, rust, polyglot). Hooks, CI and `check-all` call those; `format` and `lint` stay for people. Migration entries `check-only-recipes` and `pre-commit-check-only`.
- **TypeScript lint passed a flag ESLint doesn't have.** The lint recipe ran `eslint . --fix --max-complexity 10`, and ESLint rejects `--max-complexity`, so `just check-all` failed on every TypeScript project. The complexity limit is now `complexity: ['error', 10]` in a new `eslint.config.mjs` template. Migration entry `ts-eslint-complexity-in-config`.
- **TypeScript tests filtered out component tests.** `test` and `coverage` ran `vitest run tests`, a path filter that dropped typescript-ui's browser project, so component tests under `src/components/` never ran or counted toward coverage. The vitest configs now name their projects (`unit`, `browser`, `spec`) and the recipes select them by name. Coverage thresholds pass as `--coverage.thresholds.lines`; current Vitest silently ignored the old `--coverage.lines`. The "no tests yet" guard is unchanged. Migration entry `ts-vitest-projects-by-name`.
- **`ci-gates` templates ran commands that don't exist.** Gate 4 ran `pnpm dlx claude-code --ci /audit --ci`, and the UI additions ran `/fff:audit --type ui --ci` as a shell step. FFFlow has no headless way to run a skill in CI, so gate 4 is now a marked stub that passes; a project can wire audits itself (for example with `anthropics/claude-code-action`). Every gate step is now a `just` recipe, matching the hooks, and every job installs `just` (`extractions/setup-just@v4`). `pnpm/action-setup@v6` reads `packageManager` instead of pinning `version: 9`. Node moves 20 → 24, since Vitest 5 needs 22.12+. UI jobs install Chromium for browser-mode tests. The RID cartridge's CI step is now `just spec-audit`. Migration entry `ci-workflow-recipes`.
- **typescript-ui's sample Button test failed out of the box.** There was no Vitest setup file, so jest-dom's matchers weren't registered and Testing Library never cleaned up between tests ("multiple elements found"). The cartridge now ships `vitest.setup.ts` per lane, the browser project lists it in `setupFiles`, `@testing-library/jest-dom` is in both lanes' devDeps, and the cartridge documents the tsconfig additions `tsc` needs (`jsx`, jest-dom types). Migration entry `ui-vitest-setup`.
- **typescript-ui templates pinned stale majors.** They pinned React 18, Storybook 8.3, Vitest 2 and Vite 5, plus `@storybook/addon-essentials`, `addon-interactions` and `test-runner`, which no longer exist. They're now React 19, Storybook 10 (`storybook/test` imports, types from the framework package, `@storybook/addon-vitest` running story `play()` functions as a `storybook` Vitest project), Vitest 5 browser mode with `provider: playwright()` from `@vitest/browser-playwright`, and Vite 8. The base TypeScript devDeps move with them (Vitest 5, ESLint 10, `typescript-eslint`). Ranges are caret-major and the cartridge marks them "known-good as of 2026-11", with a note to check each with `pnpm view <pkg> version` at `stack-init` time. Verified end to end on the React lane: component tests, story tests (including a11y) and `tsc` pass. Migration entry `ui-toolchain-majors`.
- **`stack-init`: pnpm 10+ failed the install with `ERR_PNPM_IGNORED_BUILDS`.** pnpm now runs dependency build scripts only for approved packages, and the toolchain needs esbuild's (and, for typescript-ui, Playwright's). `stack-init` now pre-approves exactly those in `pnpm-workspace.yaml` under both keys pnpm has used: `onlyBuiltDependencies` (pnpm 10) and `allowBuilds` (later). If the error still appears, it explains what happened before showing pnpm's output. It also makes sure `package.json` carries `packageManager` for CI.
- **`plan-breakdown` asked for sign-off before any file existed.** Step 2 proposed task titles in chat and step 3 wrote the files, so there was nothing on disk to review scope, out-of-scope or acceptance against. It now drafts `tasks/task-N.md` first, points the user at the files, and iterates on them in place.
- **`work-epic` couldn't find the umbrella issue** ([#5](https://github.com/zerotechdebt/ffflow/issues/5)). Step 4 searched titles for `Epic <epic-id> — …`, but captured epics are titled `Epic: <plan title>`. `<epic-id>` is the issue number, so it now reads the issue directly with `gh issue view <epic-id>`.
- **Task issues stayed open after merging into a non-default branch.** GitHub ignores `Closes #N` unless the PR targets the default branch. `work-issue` now checks the base. When it isn't the default branch, the PR body says so up front, and a new post-merge phase closes the issue with `gh issue close` and a link to the PR. `work-epic`'s PR body carries the same note, and its post-merge step says it is what closes the tasks. Branch-base logic is unchanged.
- **Markdown capture numbered tasks across phases** ([#6](https://github.com/zerotechdebt/ffflow/issues/6)). The protocol and the `T<N>` title ordinal number tasks per phase, so a phase-2 task could be file `task-3` but title `T1`. Numbering now restarts per phase, and files live in `docs/tasks/<slug>/phase-P/` so two phases' `task-1.md` don't collide. Single-slice plans keep the flat layout. Migration entry `markdown-task-paths-per-phase` (informational; in-flight captures are left alone).
- **RID uniqueness only covered `.feature` files** ([#2](https://github.com/zerotechdebt/ffflow/issues/2)). `rid-traceability` framed RIDs as scenario tags only, so a `.feature`-only scan passed two `.test.ts` files sharing a RID. Uniqueness now spans every file kind where an `@RID` tag is legal: scenarios, unit, property and contract tests. A RID in both a `.feature` and a test file is a collision, not a link. Sub-RIDs (`@RID-AUTH-LOGIN-001b`) are documented as distinct tokens. The `rid` audit cartridge runs a project-wide duplicate scan after specdrive. Also removes a duplicated paragraph. Migration entry `rid-uniqueness-test-files`.
- **`vulns` mutated the tree and gated only on critical.** The Tier 2 recipes ran the scanner with `--fix`, so the gate rewrote manifests and lockfiles. Python's passed `--severity-threshold`, an option pip-audit doesn't have. `vulns` is now check-only, with its floor read from `vulns_threshold:` in `.ffflow/stack.yaml` (next to `justfile_maturity`; absent means `critical`, the old behavior). Fixing moves to a separate `vulns-fix` recipe. pip-audit and cargo-deny can't filter by severity, so on Python and Rust `vulns` fails on any finding that isn't explicitly ignored. Migration entry `tier2-vulns-check-only`.
- **Java had no `typecheck` recipe,** though the baseline requires one and the hooks and CI call it. It now runs `mvn -q test-compile`, and Java's `check-all` includes it.

## [0.4.3] — 2026-10-14

### Changed
- **The repo moved to [`zerotechdebt/ffflow`](https://github.com/zerotechdebt/ffflow).** It was transferred from `bryonjacob/ffflow`, so stars, forks, and issues came with it, and GitHub redirects the old URL. Existing marketplace installs keep updating with no action needed; `/plugin marketplace add zerotechdebt/ffflow` is the install command going forward. The marketplace name (`ffflow`) and plugin names (`fff`, `ppp`) are unchanged.

### Fixed
- **The beliefs block linked to a repo that never existed.** `init-ffflow`'s canonical block stamped `This project runs [FFFlow](https://github.com/bryonjacob/ffflow-plugin)` into every adopted project's root CLAUDE.md — a 404. It now links `https://github.com/zerotechdebt/ffflow`, and the block's marker moves to `v0.4.3` so `beliefs-block` sees older blocks as stale. New migration entry `ffflow-repo-url` finds the old link in existing projects and replaces it.
- README install instructions now use `/plugin marketplace add zerotechdebt/ffflow` instead of a local-path placeholder. Repo-layout trees in the design docs name the root `ffflow/`.

## [0.4.2] — 2026-10-07

### Fixed
- **`work-epic` now queries the task label format emitted by `plan-capture`.** Task discovery uses `epic-<epic-id>` instead of the mismatched `epic:<epic-id>`, so captured tasks are found correctly.
- **`plan-capture` now burns the execution ordinal into generated task-issue titles, honoring `work-epic`'s ordering invariant.** `work-epic` treats issue *titles* as the ground truth for execution order (sort by the `T<N>` prefix, never by issue number), but the GitHub capture cartridge created tasks with `--title "<task title>"` — no ordinal — so a real `/fff:work-epic` run found no `T<N>` to sort on and had to reconstruct the order by hand. The producer was never honoring the invariant. Task titles now carry the ordinal as `T<N> — <title>` for both roadmap and single-slice plans. `<N>` is the task's 1-based position in the phase's dependency-ordered list.
- **Capture-time guardrail.** `plan-capture` (and the github-issues cartridge) now verify every created/updated task title matches `^T\d+ — ` and refuse — reporting the offenders — if any lack it, so generation can't silently regress to unordered titles.
- **`work-epic` legacy fallback.** If any task title lacks a `T<N>` ordinal — whether the whole epic predates the scheme or it was only partially recaptured — `work-epic` falls back to the epic issue's checklist order for every task and warns, instead of mixing ordering schemes or guessing. The ordering invariant and epic-title handling are otherwise unchanged.

## [0.4.1] — 2026-09-06

### Fixed
- **`work-issue` no longer instructs agents to stamp `.ffflow/audit.yaml`.** The skill's Outputs list said to update the file "if any audited file is touched" — but a stamp means an auditor validated the file, not that its editor touched it. Since `work-issue` runs on nearly every leaf task, that line meant every ordinary PR was self-certifying its own changes into the one record that's supposed to be independent of the author. Reported from a downstream project where 9 of 10 `audit.yaml`-touching commits were self-stamps and only 1 was a real audit run. The invariant — "`audit.yaml` is written by auditors only; an editor never stamps its own work" — is now stated explicitly in `audit/SKILL.md`. `characterize` writing `characterized: true` for spec entries it just authored remains the one sanctioned exception (that's an auditor-shaped act, not self-certification of a code change).

## [0.4.0] — 2026-08-23

### Added
- **Invariant §2.10 — Hierarchical CLAUDE.md is how the codebase explains itself.** Promotes per-module CLAUDE.md from an audit-cartridge coverage rule to a professed, first-class FFFlow belief. Explains the mechanism (proximity loading is the only context-routing that fires before the model chooses what to read) and the four consequences: locality beats volume, root stays a map, freshness becomes scopeable, and it's the spec's habitat at L0/L1.
- **Invariant §2.11 — Beliefs are stamped into the project, not just professed by the plugin.** A downstream session reads *that project's* CLAUDE.md, never the plugin's design docs. Beliefs now ship into the repo as a managed, versioned marker block.
- **`/fff:upgrade-ffflow`** — new skill. Reconciles a project against the current plugin version: reads the stamp, walks the migration ledger, duck-types unstamped repos, applies remediations with per-entry confirmation, re-stamps.
- **`ffflow_version` / `ffflow_upgraded`** in `.ffflow/config.yaml` — records which plugin version a repo was last reconciled against, distinct from the config's own schema `version`.
- **`plugin/docs/migrations.md`** — the migration ledger. Per-version, repo-affecting changes with detection heuristics and remediations.
- **`CHANGELOG.md`** — this file.
- **Managed beliefs block** written by `init-ffflow` into the project's root CLAUDE.md, delimited by `<!-- ffflow:beliefs ... -->` markers and refreshed by `upgrade-ffflow`.

### Changed
- `init-ffflow` now writes the beliefs block and the version stamp in addition to `.ffflow/config.yaml`. This is a deliberate narrowing of its long-standing "don't write project-level files outside `.ffflow/config.yaml`" anti-pattern — the beliefs block is the one exception, and it's confined to a marker-delimited region.
- `work-issue` gains a module-CLAUDE.md step: creating a new module means creating its CLAUDE.md in the same PR, the same way a behavior change ships its spec update.
- `stack-init` seeds CLAUDE.md for scaffolding directories it creates.
- The `claude-md` audit cartridge's root template now names hierarchical CLAUDE.md in its Conventions block, so the convention propagates into every generated root file.

### Fixed
- **`notetoself` no longer advises committing session notes.** The skill told users to copy notes into `.ffflow/notes/` for durability past `/tmp` cleanup, while its own state table two sections later classified the note as the one piece of state scoped to a single session rather than the project. On any team past one developer the advice is actively harmful: the working-directory hash that prevents *project* collisions guarantees *person* collisions once the file is shared, producing overwrites, merge conflicts in a file nobody meant to co-author, and stale notes that read to a teammate as project truth. Durability is now answered by gitignoring, not committing. Reported by a user who got bitten by it.
- **`/fff:autopilot --decision-log` carries the same warning.** Writing a per-session decision log to a repo path had the identical trampling failure mode with no gitignore guidance.
- New migration entry `uncommit-session-notes` untracks (never deletes) already-committed notes and logs, after confirmation, offering to promote genuinely project-level content first.

### Notes
- **Backward compatible.** A repo with no `ffflow_version` still works exactly as before; it duck-types on first `/fff:upgrade-ffflow` run.

---

## [0.3.0] — 2026-08

### Added
- **Invariant §2.9 — View-layer purity**, the frontend sibling of hexagonal: the component layer is the frontend's domain, dependencies point view ← app, decompose → story → test → *then* integrate.
- `component-driven-ui` rulebook skill.
- `typescript-ui` stack cartridge (Storybook + design tokens + component triple scaffolding), with a `ui_baseline` lane of `react` or `web-components`.
- `/audit --type ui` gate.
- `adopt-ffflow --ui` for retrofitting view-layer purity onto an already-adopted project.

---

## [0.2.3] — 2026-08

### Fixed
- Four `/fff:refactor` confusion points surfaced by a real run.

---

## [0.2.2] — 2026-08

### Changed
- Audit refactor cartridge defers tool commands to the stack cartridge rather than hardcoding them.

### Added
- Rust and polyglot support in the refactor cartridge.

---

## [0.2.1] — 2026-08

### Changed
- Justfile cartridges split into per-language files.

### Added
- Rust justfile cartridge.

---

## [0.2.0] — 2026-08

### Fixed
- **specdrive is language-agnostic** — npm is its install channel, not a language constraint. Unlocked L3 for Python, Java, and Rust; all stacks now declare `max_level: L3`. (#1)

---

## [0.1.0] — 2026-08

### Added
- Initial release: plan / work / audit lifecycle, the L0–L3 dial, stack cartridges for TypeScript / Python / Java, capture backends for GitHub Issues / Linear / Jira / markdown.
- Apache 2.0 license.
