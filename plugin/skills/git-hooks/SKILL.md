---
name: git-hooks
description: Pre-commit and pre-push hooks that call justfile recipes. Level-aware: pre-commit is fast; pre-push runs the level's gates.
---

# git-hooks

## Purpose

Catch problems before code leaves the developer's machine. Pre-commit is fast (format/lint/typecheck checks); pre-push is thorough (tests + level-appropriate audits).

Hooks delegate to justfile recipes — they don't reimplement gates.

Loaded by `stack-init` when scaffolding a project. Standalone to add hooks to an existing project.

## Hooks check; they never fix

A hook that rewrites files after `git add` doesn't fix the commit. Git commits what was staged, so the commit lands unformatted and the fix sits in the working tree as an unstaged change. CI's format check then fails on a commit the hook "passed". The same goes for `lint --fix`.

So hooks call the check-only recipes: `format-check` and `lint-check`, never `format` and `lint`. Those two are for people: run `just format lint`, re-stage, commit.

## Pre-commit hook

Fast (a few seconds). Run on every commit.

```bash
#!/bin/bash
set -e
echo "Running pre-commit checks..."
just format-check
just lint-check
just typecheck
echo "Pre-commit checks passed"
```

Recipes used: `format-check`, `lint-check`, `typecheck`. These are baseline at every level. On failure, run `just format lint`, re-stage, and commit again.

## Pre-push hook

Thorough. Run on every push (slower, but still local).

```bash
#!/bin/bash
set -e
echo "Running pre-push checks..."
just check-all
# Mechanical audit checks: each runs only when the project's justfile defines it
has() { just --summary 2>/dev/null | tr ' ' '\n' | grep -qx "$1"; }
if has check-architecture; then just check-architecture; fi
if has check-docs; then just check-docs; fi
echo "Pre-push checks passed"
```

`check-architecture` (layer rules) and `check-docs` (CLAUDE.md drift) are the `audit` skill's mechanical checks. A project enables one by adding its recipe (`stack-init` does); no recipe, no step. Both are check-only and fast enough for pre-push. CI runs the same two (see `ci-gates`).

`check-all` is level-aware (see `justfile`) and check-only: it calls `format-check` and `lint-check`, not the fixers. At L2+ it includes `spec-coverage`; at L3 it includes `spec-audit`. Hooks don't have to know — they just call `check-all`.

If `check-all` is too slow for pre-push (large project), document an opt-out: `git push --no-verify` is the user's escape hatch. Don't make hooks so slow that everyone bypasses them.

## Installation

### Direct (simple)

```bash
mkdir -p .git/hooks
cat > .git/hooks/pre-commit <<'EOF'
#!/bin/bash
set -e
just format-check
just lint-check
just typecheck
EOF
chmod +x .git/hooks/pre-commit

cat > .git/hooks/pre-push <<'EOF'
#!/bin/bash
set -e
just check-all
has() { just --summary 2>/dev/null | tr ' ' '\n' | grep -qx "$1"; }
if has check-architecture; then just check-architecture; fi
if has check-docs; then just check-docs; fi
EOF
chmod +x .git/hooks/pre-push
```

### Via pre-commit framework (recommended for teams)

`.pre-commit-config.yaml`:

```yaml
repos:
  - repo: local
    hooks:
      - id: ffflow-format-check
        name: just format-check
        entry: just format-check
        language: system
        pass_filenames: false
        stages: [pre-commit]
      - id: ffflow-lint-check
        name: just lint-check
        entry: just lint-check
        language: system
        pass_filenames: false
        stages: [pre-commit]
      - id: ffflow-typecheck
        name: just typecheck
        entry: just typecheck
        language: system
        pass_filenames: false
        stages: [pre-commit]
      - id: ffflow-check-all
        name: just check-all
        entry: just check-all
        language: system
        pass_filenames: false
        stages: [pre-push]
      - id: ffflow-check-architecture
        name: just check-architecture (when defined)
        entry: bash -c 'if just --summary | tr " " "\n" | grep -qx check-architecture; then just check-architecture; fi'
        language: system
        pass_filenames: false
        stages: [pre-push]
      - id: ffflow-check-docs
        name: just check-docs (when defined)
        entry: bash -c 'if just --summary | tr " " "\n" | grep -qx check-docs; then just check-docs; fi'
        language: system
        pass_filenames: false
        stages: [pre-push]
```

Install: `pre-commit install --hook-type pre-commit --hook-type pre-push`.

The framework path is the recommended one for teams — it survives clones and stays in the repo.

## Justfile recipes

Add to the project's justfile:

```just
# Install git hooks
hooks-install:
    @if command -v pre-commit >/dev/null; then \
        pre-commit install --hook-type pre-commit --hook-type pre-push; \
    else \
        cp .githooks/pre-commit .git/hooks/pre-commit; \
        cp .githooks/pre-push .git/hooks/pre-push; \
        chmod +x .git/hooks/*; \
    fi
    @echo "Hooks installed"

# Remove git hooks
hooks-remove:
    @if command -v pre-commit >/dev/null; then \
        pre-commit uninstall --hook-type pre-commit --hook-type pre-push; \
    else \
        rm -f .git/hooks/pre-commit .git/hooks/pre-push; \
    fi
    @echo "Hooks removed"
```

## Best practices

- **Fast pre-commit.** Format / lint / typecheck checks only. Tests are pre-push.
- **Check, don't fix.** Hooks and CI call `format-check` / `lint-check`. Fixing is a person's step.
- **Thorough pre-push.** `check-all` plus the mechanical checks mirror CI's gates. Slow test tiers (`test_tiers`) stay in CI; pre-push doesn't run `test-tier pr`.
- **Match CI.** Hooks should fail for the same reasons CI does. CI calls the same recipes (see `ci-gates`). Surprises in CI = hooks aren't tight enough.
- **Fail fast.** `set -e` exits on first error.

## When to skip

`git commit --no-verify` and `git push --no-verify` bypass hooks. The user owns the choice. Reasons that justify the bypass:

- WIP commit on a feature branch (not main).
- Pre-existing failure unrelated to current change (and an issue is filed to fix it).

Reasons that don't:
- "It's a small change." Hooks catch small-change bugs.
- "The CI will catch it." CI rejects after the user already context-switched.

## Anti-patterns

- Hooks that bypass the justfile (running tools directly). Drift between hook and `check-all`.
- Hooks that call `format` or `lint`. They rewrite files after staging, so the commit lands unfixed and CI rejects it.
- Hooks so slow nobody uses them. Either speed them up or move work to pre-push.
- Installing hooks without committing the config (so other devs don't get them). Use the pre-commit framework.

## Friction addressed

- Format/lint problems shipping to CI when they could've been caught locally.
- "Works on my machine but fails in CI" → hooks force the same checks locally.
- Onboarding new developers without hooks installed.
