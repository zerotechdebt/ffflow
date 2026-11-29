---
name: justfile
description: Justfile interface and maturity model for FFFlow — baseline recipes every project implements (test, lint, format, format-check, lint-check, check-all, etc.), config-driven port recipes (affected, test-tier, compliance scanners, deploy/promote, dev-up/dev-down), plus tier cartridges (Tier 1 quality, Tier 2 security, Tier 3 advanced, Tier 4 polyglot orchestration).
---

# justfile

## Purpose

The shared build interface every FFFlow project implements, plus the maturity model for adding tier-specific patterns over time.

Two concerns combined into one skill:
1. **Baseline interface** — the recipes every project has, under exact names so people and tooling can call them.
2. **Maturity model** — when and why to add Tier 1–4 patterns. Cartridges under `cartridges/` carry the recipes for each tier.

## Terminology: Level vs. Tier

- **Level (L0–L3)** = FFFlow methodology rigor (declared in `.ffflow/config.yaml`). Affects spec discipline.
- **Tier (0–4)** = justfile maturity (orthogonal to level). Affects build-interface completeness. Declared as `justfile_maturity: <0–4>` in `.ffflow/stack.yaml`; absent means 0.

A project at FFFlow L1 might be at justfile Tier 0 (just bootstrapped) or Tier 3 (production). Pick each independently.

## Baseline (Tier 0) — every project

```just
set shell := ["bash", "-uc"]

# Show all available commands
default:
    @just --list

# Install dependencies and setup development environment
dev-install:
    <install deps, create venvs, download tools>

# Format code (auto-fix)
format:
    <auto-fix whitespace/style>

# Check formatting without writing files
format-check:
    <report unformatted files, exit non-zero; never write>

# Lint code (auto-fix, complexity threshold=10)
lint:
    <auto-fix linting, complexity=10>

# Lint without fixing (complexity threshold=10)
lint-check:
    <report lint findings, exit non-zero; never write>

# Type check code
typecheck:
    <static type checking>

# Run unit tests
test:
    <unit tests only, fast>

# Run unit tests with coverage threshold
coverage:
    <unit tests, 95% threshold, blocks if below>

# Run all quality checks without modifying files (fastest first)
check-all: format-check lint-check typecheck coverage
    @echo "All checks passed"

# Remove generated files and artifacts
clean:
    <remove build artifacts, caches>
```

Stub what you can't implement: `@echo "not implemented"`. Stubs signal intent and pass the interface check.

## FFFlow additions

These engage based on FFFlow level (not justfile tier):

**L2+ recipes:**

```just
# Run BDD spec tests
spec-test:
    <run Gherkin scenarios only>

# Run spec tests with coverage threshold (80%)
spec-coverage:
    <spec tests, 80% threshold>
```

When present, `check-all` extends:
```just
check-all: format-check lint-check typecheck coverage spec-coverage
```

**L3 recipes:**

```just
# Run spec traceability audit (RID/specdrive).
# specdrive is a language-agnostic CLI on npm — same invocation on every stack.
# TypeScript projects may use `pnpm specdrive audit`; all others use `npx specdrive audit`.
spec-audit:
    <npx specdrive audit  (or `pnpm specdrive audit` on TypeScript)>

# Run mutation testing
mutate:
    <stryker / mutmut / PIT>
```

At L3, `check-all` includes `spec-audit` (but NOT `mutate` — slow gates kill the loop):
```just
check-all: format-check lint-check typecheck coverage spec-coverage spec-audit
```

## Ports: config-driven recipes

Some recipes vary by project along a named dimension, a **port**. The project picks an adapter in config; the recipe body comes from that adapter's cartridge. Every port key is optional, and an absent key means the pre-0.5.0 behavior.

| Port | Recipes | Config | Cartridge |
|---|---|---|---|
| Affected graph | `affected` (used by `test-smart`) | `affected.adapter`, `branches.pr_base` in `.ffflow/config.yaml` | [`cartridges/affected.md`](cartridges/affected.md) |
| Test tiers | `test-tier TIER` | `test_tiers` in `.ffflow/config.yaml` | [`cartridges/test-tiers.md`](cartridges/test-tiers.md) |
| Mechanical checks | `check-architecture`, `check-docs` | the audit cartridges' tool configs | `audit` skill (`architecture`, `claude-md` cartridges) |
| Compliance | `vulns`, `licenses`, `sbom`, `secrets` | `compliance` in `.ffflow/stack.yaml` | [`cartridges/tier-2-security.md`](cartridges/tier-2-security.md) |
| Deploy target | `deploy ENV`, `promote` | `deploy` in `.ffflow/stack.yaml`, `branches.promotion` | [`cartridges/tier-3-advanced.md`](cartridges/tier-3-advanced.md) + `targets/` |
| Local runtime | `dev-up`, `dev-down`, `dev-env`, `seed` | `runtime.kind` in `.ffflow/stack.yaml` | [`cartridges/tier-3-advanced/runtime/compose.md`](cartridges/tier-3-advanced/runtime/compose.md) |

**Say when config overrides a default.** A recipe that uses a config value instead of its default prints one line to stderr naming the value and its file, for example `branch model: pr_base=integ (from .ffflow/config.yaml)`. Stdout stays clean for callers that parse it.

**Arguments are positional.** Port recipes read their arguments as `"$1"`, `"$2"`, `"$@"`, never as `{{ARG}}` inside shell: just pastes `{{…}}` into the script text before the shell parses it, so `just deploy 'x$(touch P)'` would run the substitution. Put this once at the top of the justfile:

```just
set positional-arguments
```

Use `{{…}}` only for values the justfile itself fixes (a variable such as `runtime_ports`, or `vulns_threshold`, which is whitelisted).

**Reading config.** Port recipes read `.ffflow/*.yaml` with this private helper (stdlib-free; `awk` only). It walks block mappings by indentation. `value` mode returns a leaf as written (a scalar, or a flow list such as `[unit, integration]`); `keys` returns a mapping's child keys; `list` returns a list's items one per line, unquoted, from either a flow list or a block list (`- unit`). Write mappings in block style: a flow map (`promotion: { kind: none }`) on the path to the key being read fails with `flow-style maps aren't supported for <key>; use block style`. Include it once per justfile.

```just
# Print the value at a dotted PATH in a .ffflow YAML file (MODE=keys: child keys; MODE=list: list items, one per line); nothing when absent
_yaml FILE PATH MODE='value':
    #!/usr/bin/env bash
    [ -f "$1" ] || exit 0
    awk -v want="$2" -v mode="$3" -v q="'" '
      function unq(s) { sub(/^[ \t]+/, "", s); sub(/[ \t]+#.*$/, "", s); sub(/[ \t]+$/, "", s); gsub("^[\"" q "]|[\"" q "]$", "", s); return s }
      function items(v,   k, a, i) {
        if (v !~ /^\[/) { if (v != "") print v; return }
        gsub(/^\[|\]$/, "", v); k = split(v, a, ",")
        for (i = 1; i <= k; i++) { a[i] = unq(a[i]); if (a[i] != "") print a[i] }
      }
      coll && /^[[:space:]]*(#|$)/ { next }
      coll { ind = match($0, /[^ ]/) - 1
             if (ind >= cind && substr($0, ind + 1, 1) == "-") { items(unq(substr($0, ind + 2))); next }
             exit }
      /^[[:space:]]*(#|-|$)/ { next }
      { ind = match($0, /[^ ]/) - 1; line = substr($0, ind + 1); c = index(line, ":"); if (c == 0) next
        key = substr(line, 1, c - 1); val = unq(substr(line, c + 1))
        while (n > 0 && ids[n] >= ind) n--; n++; ids[n] = ind; ks[n] = key
        p = ks[1]; for (i = 2; i <= n; i++) p = p "." ks[i]
        if (val ~ /^\{/ && (p == want || index(want, p ".") == 1)) {
          printf "%s: flow-style maps aren%st supported for %s; use block style\n", FILENAME, q, p > "/dev/stderr"; bad = 3; exit }
        if (mode == "keys") { if (p == want "." key) print key; next }
        if (p == want) { if (mode != "list") { print val; exit } if (val != "") { items(val); exit } coll = 1; cind = ind } }
      END { exit bad }' "$1"

# Print the PR base branch: branches.pr_base, else branches.trunk, else main
_pr_base:
    #!/usr/bin/env bash
    set -euo pipefail
    b=$(just _yaml .ffflow/config.yaml branches.pr_base)
    [ -n "$b" ] || b=$(just _yaml .ffflow/config.yaml branches.trunk)
    if [ -n "$b" ]; then echo "branch model: pr_base=$b (from .ffflow/config.yaml)" >&2; else b=main; fi
    echo "$b"
```

No recipe hard-codes `main` or `origin/main`. Recipes that need a base call `_pr_base` (or `_affected-base`, from the affected cartridge).

**Interface check.** A port's recipes are required once its config is set: `test_tiers` → `test-tier`; `affected.adapter` → `affected` from that adapter; `runtime.kind: compose` → `dev-up`, `dev-down`, `seed`; `deploy.target` other than `none` → `deploy`, `promote`. The mechanical checks are enabled by having the recipe (see the `audit` skill).

## Rules

- **Exact names, true comments.** Recipe names must match; tooling calls them. Every recipe carries a one-line comment saying what it does in this project. A cartridge's comment is the default wording for the default recipe. When your recipe differs (a severity, a threshold, an allow-list in place of a deny-list), its comment says what it really does.
- **All required recipes present (per tier and level).** Stub missing ones.
- **Fixers and checkers are separate recipes.** `format` and `lint` rewrite files; they are for people. `format-check` and `lint-check` only report; hooks, CI and `check-all` call those. A gate that rewrites files after they were staged passes a commit that CI then rejects: the commit holds the unfixed content and the fix sits unstaged in the working tree.
- **`check-all` never writes.** Order: format-check, lint-check, typecheck, coverage, spec-coverage, spec-audit. Fastest first. Run `just format lint` first when you want fixes.
- **`test` vs `spec-test`.** `test` runs unit tests. `spec-test` runs BDD scenarios. They do not overlap. `coverage` measures unit coverage. `spec-coverage` measures spec coverage.
- **`mutate` is NOT in `check-all`.** Mutation testing is slow. Run it explicitly or on a schedule (e.g., weekly via CI cron). This rule is the single source of truth — other skills reference it rather than restating.

## The tier ladder

Five tiers. Start at 0. Add tiers when needed. YAGNI applies at every step.

| Tier | Theme | Cartridge | When |
|---|---|---|---|
| 0 | Baseline (above) | — | All projects, no exceptions |
| 1 | Quality patterns: test-watch, integration-test, complexity, loc, duplicates, slowtests | `cartridges/tier-1-quality.md` | Setting up CI/CD; multi-developer; fast feedback wanted |
| 2 | Security and compliance: vulns, vulns-fix, licenses, sbom, secrets, doctor | `cartridges/tier-2-security.md` | Deploying to production; compliance |
| 3 | Production: test-smart, deploy, promote, migrate, logs, status; local runtime (dev-up, dev-down, seed) | `cartridges/tier-3-advanced.md` | Production deployment; database-backed |
| 4 | Polyglot: multi-language orchestration | `cartridges/tier-4-polyglot.md` | Monorepo / multiple languages |

Cartridges are markdown files under `cartridges/`. Load only the cartridge(s) for tiers you're activating.

**Cartridge lookup** (port `justfile` for a tier's concept file and each `<tier>/<stack>` part; ports `affected`, `deploy-target`, `runtime` named by `affected.adapter`, `deploy.target`, `runtime.kind`). Look for `.ffflow/cartridges/<port>/<name>.md` in the project first, then the shipped cartridge; if the project's copy is used, print `cartridge <port>/<name>: project-local (.ffflow/cartridges/…)`. If a project-local cartridge's `ffflow:` range excludes this plugin's version, warn and use it anyway. Ports and manifest: [`docs/cartridges.md`](../../docs/cartridges.md). A project can add a stack fff doesn't ship by writing only the parts: `.ffflow/cartridges/justfile/tier-1-quality/go.md`.

## Progression

**Typical paths:**
- Web app: 0 → 1 → 2 → 3
- Library: 0 → 1 → 2 (no deployment)
- Monorepo: 0 → 1 → 4 → 2
- Solo project: 0 → 2 (skip quality overhead)

**Non-linear allowed.** Add specific recipes without completing a full tier:
```bash
/stack-init upgrade vulns       # Add vulns from Tier 2, skip rest
```

**When to stop.** Do not add a tier you will not use. No CI? Skip Tier 1. No deployment? Skip Tier 3. Single language? Skip Tier 4.

## Per-level interface check

`stack-assess` runs the interface check:

| Level | Required recipes (Tier 0 baseline) |
|---|---|
| L0/L1 | default, dev-install, format, format-check, lint, lint-check, typecheck, test, coverage, check-all, clean |
| L2 | above + spec-test, spec-coverage |
| L3 | above + spec-audit, mutate |

Missing required recipes are a finding. Stubs satisfy the requirement.

Plus the recipes of every tier up to the declared `justfile_maturity`, plus the port recipes whose config is set (see Ports).

## Stack implementations

See the `stack` skill's cartridges (`python.md`, `typescript.md`, `java.md`, `polyglot.md`) for the per-stack recipe content (which tool implements each recipe).

## Anti-patterns

- Renaming recipes (`format` → `fmt`, `test` → `t`). Tooling expects exact names.
- A recipe with no comment, or a comment describing something other than what it runs.
- Putting integration tests in `test`. Use a separate recipe (`integration-test`, from Tier 1).
- Adding `mutate` to `check-all`. Slow gates kill the loop.
- Calling `format` or `lint` from a hook, CI or `check-all`. Gates check; people fix.
- Skipping Tier 0. Baseline is non-negotiable.
- Adding all tiers upfront. YAGNI.
- Blocking on `spec-audit` failures in local dev. CI-only gate.
- Hard-coding `origin/main` (or any branch) in a recipe. Read the base from `branches` via `_pr_base`.
