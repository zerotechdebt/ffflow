---
name: stack-assess
description: Compare the current project to its declared stack and level — identify missing tools, version mismatches, configuration gaps, level upgrade readiness.
---

# stack-assess

## Purpose

Read-only audit. Compares what's installed and configured against what the declared stack + level requires. Produces a report; modifies nothing.

Used standalone, or invoked by `stack-init` to compute the upgrade plan.

## Inputs

- `.ffflow/config.yaml` — level, stack.
- Optional `--target-level <L0|L1|L2|L3>` to assess against a level different from the configured one (useful for "what would I need to upgrade to L2?").

## Outputs

Console report.

## Flow

### 1. Read config

- Level (default L0).
- Stack (a shipped name such as `python`, `typescript`, `java`, `polyglot`, or a project-local one — resolves to a `stack` cartridge by the lookup below).
- `.ffflow/stack.yaml` overrides if present, including `justfile_maturity` (0–4; absent means 0), `compliance` (with `compliance.vulns_threshold`, or 0.4.4's top-level `vulns_threshold`; absent means critical), `deploy` and `runtime`.
- Port keys in `.ffflow/config.yaml`: `branches`, `affected`, `test_tiers`.

If no config: report "no FFFlow config; run /init-ffflow first" and exit.

**Cartridge lookup** (ports `stack`, `justfile`, `affected`, `deploy-target`, `runtime`, each named by its config value). Look for `.ffflow/cartridges/<port>/<name>.md` in the project first, then the shipped cartridge; if the project's copy is used, print `cartridge <port>/<name>: project-local (.ffflow/cartridges/…)`. If a project-local cartridge's `ffflow:` range excludes this plugin's version, warn and use it anyway. Ports and manifest: [`docs/cartridges.md`](../../docs/cartridges.md).

### 2. Load stack skill

Read the stack skill's dimensions YAML. This is the canonical "what should be in place at level N."

### 3. Probe project

For each dimension active at the configured level:

- **package_manager**: lockfile present? `<tool> --version` returns OK?
- **formatter / linter / type_checker / test_runner**: tool installed? config in expected location? recipe in justfile?
- **coverage_tool + threshold**: configured at the right floor?
- **complexity_limit**: enforced (lint rule present)?
- **bdd_runner (L2+)**: installed? `specs/` directory exists?
- **property_runner (L2+)**: installed? any `@property-based` scenarios?
- **mutation_tool (L3)**: installed? `mutate` recipe in justfile?
- **spec_audit_cli (L3)**: `npx specdrive` resolvable (Node/npm present)? `spec-audit` recipe in justfile? specdrive is a language-agnostic CLI run via npx on every stack — a missing-specdrive gap is "install Node," never "this stack can't do L3."

Mark each as `OK`, `missing`, `misconfigured`, or `lower-than-floor`.

### 4. Justfile & infra checks

- Baseline `justfile` recipes present (`test`, `lint`, `lint-check`, `format`, `format-check`, `typecheck`, `coverage`, `check-all`)? `check-all`, hooks and CI call the check-only recipes, never `format`/`lint`?
- Pattern groups present for every tier up to `justfile_maturity` (orthogonal to FFFlow level). Recipes from a higher tier are fine; report them, don't demand the rest. A tier's expected recipes are the `provides:` of its resolved cartridge (`justfile/tier-N-…`, local or shipped); the shipped lists are:
  - Tier 1: `tier-1-quality.md` (test-watch, integration-test, complexity, loc, duplicates, slowtests)
  - Tier 2: `tier-2-security.md` (vulns, vulns-fix, licenses, sbom, secrets, doctor). Every scanner must be check-only (no `--fix`); `vulns`' floor is `compliance.vulns_threshold` (or top-level `vulns_threshold`; absent means critical). A `lic` recipe with no `licenses` is the pre-0.5.0 name: report it, suggest the rename plus `alias lic := licenses`.
  - Tier 3: `tier-3-advanced.md` (test-smart, migrate, logs, status; deploy and promote when `deploy.target` is set)
  - Tier 4 (polyglot only): `tier-4-polyglot.md`
- Port recipes present for every port key that's set (the `justfile` skill's Ports section): `test_tiers` → `test-tier`; `affected.adapter` → an `affected` whose body matches the adapter (`turbo` / `nx` / `git diff`); `deploy.target` → `deploy` (with the `_deploy-guard` dependency) and `promote`; `runtime.kind: compose` → `dev-up`, `dev-down`, `seed`. Port recipes need `set positional-arguments`; a port recipe that pastes an argument into shell as `{{ARG}}` (an injection risk) is a finding.
- No recipe hard-codes a branch (`grep -nE 'origin/main|--changed main' justfile`). Report hits; `affected` / `_pr_base` replace them.
- **Test tiers cover the full suite.** With `test_tiers`, every tier under `tiers` appears in `run.merge` or `run.nightly` (or one of them is `all`). A tier only `local` or `pr` runs is a gap: the full suite runs nowhere.
- **Suppressions.** If the suppressions file exists (`compliance.suppressions`, default `.ffflow/suppressions.yaml`), list entries that are expired, expire within 14 days, or lack `reason` / `expires`. Expired entries fail their scanner.
- **Mechanical checks.** For each of `check-architecture` and `check-docs`: recipe present? `check-docs` also needs the vendored script:
  - `.ffflow/bin/doc_staleness.py` missing → `✗` (the recipe can't run).
  - present but differs from the plugin's copy (`cmp -s .ffflow/bin/doc_staleness.py "${CLAUDE_PLUGIN_ROOT}/skills/audit/scripts/doc_staleness.py"`) → `~ stale vendored copy`; re-run `/fff:stack-init` to refresh it.
  - `check-architecture` present but no layer-rules config (`.importlinter`, `[tool.importlinter]`, `.dependency-cruiser.cjs`) → note only: it's the configured no-op.
- Git hooks installed? Pre-push runs `check-architecture` / `check-docs` when the recipes exist?
- CI workflow installed (`ffflow-ci.yml`)? Its triggers match `branches` (no hard-coded `main` when `branches.pr_base` / `trunk` say otherwise)? With `test_tiers`: gate 2 runs `just test-tier pr`, and `ffflow-merge.yml` and `ffflow-nightly.yml` exist?

### 4a. Project-local cartridges

If `.ffflow/cartridges/` exists, run the contract checks and the listing:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/cartridges/contracts.py" --check .ffflow/cartridges
python3 "${CLAUDE_PLUGIN_ROOT}/skills/cartridges/contracts.py" --list .
```

Report each local cartridge: `✓` passes, `✗` fails (with the checker's reason), `~` passes with a warning (an `ffflow:` range that excludes this version). Mark the ones that override a shipped cartridge; an override doesn't receive the shipped copy's fixes, so name it even when it passes.

### 5. FFFlow adoption checks

- `.ffflow/config.yaml` present and parseable.
- `.ffflow/audit.yaml` present.
- Spec directory exists per stack convention (`docs/specs/` at L0/L1, `specs/` at L2+).
- At L3: RID tags found in any `.feature` file? Mutation runs configured?

### 6. Report

```
Stack assessment: python (cartridge) @ L1
=====================================

Toolchain
  uv (package_manager)         ✓ 0.4.18
  ruff format                  ✓ 0.4.1
  ruff check (linter)          ✓ 0.4.1
  mypy strict                  ✓ 1.10.0
  pytest                       ✓ 8.2.0
  coverage.py @ 95             ✓ configured
  complexity ≤ 10              ✗ ruff config missing C90 rule

Justfile
  Baseline interface           ✓
  Tier 1 patterns (quality)        partial — missing slowtests, duplicates
  test-tier (test_tiers set)   ✓  e2e runs in nightly only
  check-architecture           ✓  (no layer rules configured)
  check-docs                   ~  .ffflow/bin/doc_staleness.py differs from the plugin's copy

Cartridges (project-local)
  tracker/youtrack             ✓  new name (capture: youtrack)
  affected/git-diff            ~  overrides shipped; ffflow ">=0.6.0" excludes 0.5.0
  justfile/tier-1-quality/python ✗  overrides shipped; provides: 'slowtests' has no recipe heading

Infrastructure
  pre-commit hook              ✓
  pre-push hook                ✓
  ffflow-ci.yml                ✗ missing

FFFlow adoption
  .ffflow/config.yaml          ✓
  .ffflow/audit.yaml           ✓
  docs/specs/                  ✓ (8 spec files)

Summary: 4 gaps at L1.
Next: /stack-init                                # apply missing pieces
      /stack-init upgrade quality                # add just the Tier 1 patterns
      /stack-assess --target-level L2            # see what L2 would require
```

## Symbols

- `✓` present and correct
- `✗` missing
- `~` present but misconfigured
- `partial` present but incomplete

## YAGNI guidance

Don't push every project to L3. Recommendations should match the project's needs:

- Library with no business rules → L0 or L1 is fine.
- Prototype → L0.
- Internal tool with a stakeholder team → L1.
- Customer-facing core with regulated behavior → L2 or L3.

When `--target-level` would imply a level the project doesn't need, flag it explicitly:

> Note: target L3 is high overhead for a project of this size. Consider whether L2 meets your needs.

## Anti-patterns

- Recommending level upgrades the user didn't ask for.
- Writing files. This skill is read-only.
- Conflating "level" with "stack maturity." They're orthogonal — a TypeScript project can be at L0 with a full Stryker setup, or at L3 without it.
