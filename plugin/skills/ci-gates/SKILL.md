---
name: ci-gates
description: GitHub Actions workflow templates for FFFlow projects — runs level-appropriate quality gates as PR checks by calling the same justfile recipes as the git hooks.
---

# ci-gates

## Purpose

Provide CI workflow templates that run FFFlow's quality gates as PR checks. The workflow is level-aware: more checks engage at higher levels.

**CI calls justfile recipes, the same ones the git hooks call.** Every gate step is `just <recipe>`, so CI and hooks fail for the same reasons and a stack's tooling lives in one place (its justfile cartridge). Only the setup steps differ per stack.

**Skill-based audits are not run in CI yet.** `/fff:audit` is a Claude Code skill, and FFFlow has no supported headless entry point for running a skill in CI. Gate 4 ships as a clearly marked stub that passes; deterministic checks that have their own CLI (specdrive via `just spec-audit`, complexity via `just lint-check`) do run.

## When to invoke

- `stack-init` invokes this when scaffolding CI.
- Standalone to refresh or upgrade an existing workflow.

## Inputs

- `.ffflow/config.yaml` — level, stack.
- Optional `--workflow-file <path>` to override default `.github/workflows/ffflow-ci.yml`.

## Outputs

- `.github/workflows/ffflow-ci.yml` written or updated.
- Optional: branch protection guidance for the user to apply manually (this skill doesn't `gh repo edit` settings).

## Gate model

Four gates, but only the ones active at the project's level run.

| Gate | What it checks | Recipes | Active at level |
|---|---|---|---|
| 1. Structure | format, lint (incl. complexity), typecheck | `format-check`, `lint-check`, `typecheck` | L0+ |
| 2. Correctness | unit tests, spec tests (if L2+) | `test`, `spec-test` | L0+ |
| 3. Coverage | unit coverage threshold, spec coverage at L2+ | `coverage`, `spec-coverage` | L0+ |
| 4. Maintainability | FFFlow audits (stub until a headless entry point exists); mutation tests (L3, weekly) | `mutate`, `spec-audit` | L1+ |

Gates use the check-only recipes. `format` and `lint` rewrite files and never run in CI.

## Tool versions

Known-good as of 2026-11. Check each action's latest major when writing the workflow.

- `pnpm/action-setup@v6` with **no `version` input**: it reads `packageManager` from `package.json`, so CI runs the pnpm the project pins. A `version:` input that disagrees with `packageManager` fails the job. `stack-init` makes sure `package.json` has `"packageManager": "pnpm@<version>"`.
- Node **24**. Vitest 5 requires Node `^22.12 || >=24`.
- `extractions/setup-just@v4` installs `just`, so CI can call the recipes.
- `actions/checkout@v7`, `actions/setup-node@v7`, `actions/upload-artifact@v7`.

## Template (TypeScript stack, L1)

`.github/workflows/ffflow-ci.yml`:

```yaml
name: FFFlow CI

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]

jobs:
  gate-1-structure:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: pnpm/action-setup@v6          # version comes from package.json "packageManager"
      - uses: actions/setup-node@v7
        with: { node-version: '24', cache: 'pnpm' }
      - uses: extractions/setup-just@v4
      - run: pnpm install --frozen-lockfile
      - name: Format check
        run: just format-check
      - name: Lint (includes the complexity limit)
        run: just lint-check
      - name: Typecheck
        run: just typecheck

  gate-2-correctness:
    needs: gate-1-structure
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: pnpm/action-setup@v6
      - uses: actions/setup-node@v7
        with: { node-version: '24', cache: 'pnpm' }
      - uses: extractions/setup-just@v4
      - run: pnpm install --frozen-lockfile
      - name: Unit tests
        run: just test

  gate-3-coverage:
    needs: gate-2-correctness
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: pnpm/action-setup@v6
      - uses: actions/setup-node@v7
        with: { node-version: '24', cache: 'pnpm' }
      - uses: extractions/setup-just@v4
      - run: pnpm install --frozen-lockfile
      - name: Unit coverage
        run: just coverage
      - uses: actions/upload-artifact@v7
        if: always()
        with: { name: coverage, path: coverage/ }

  gate-4-maintainability:
    needs: gate-3-coverage
    runs-on: ubuntu-latest
    steps:
      # STUB. FFFlow's audits (/fff:audit) are a Claude Code skill, and there is no
      # supported headless entry point for running a skill in CI yet. This gate does
      # not run them and does not fail. Run /fff:audit locally before review.
      #
      # Opt-in, project-owned: a project that wants audits in CI can wire them itself,
      # for example with anthropics/claude-code-action (needs an Anthropic API key or
      # OAuth token as a repo secret; see that action's README for its inputs).
      # FFFlow does not ship or test that wiring, and its output is not the
      # `/fff:audit --ci` JSON contract.
      - name: FFFlow audits (not wired)
        run: echo "FFFlow audits do not run in CI yet. Run /fff:audit locally; see the ci-gates skill."
```

At `justfile_maturity` 1+, gate 4 can also run the Tier 1 `complexity` report (`just complexity`); it is informational by default.

## Template additions (L2)

Add spec tests + spec coverage to gates 2 and 3:

```yaml
      - name: Spec tests
        run: just spec-test

      - name: Spec coverage
        run: just spec-coverage
```

## Template additions (UI stacks — `typescript-ui`)

Gates 2 and 3 run the `browser` Vitest project (component tests), so they need a browser. Add, after `pnpm install`:

```yaml
      - name: Install Playwright Chromium
        run: pnpm exec playwright install --with-deps chromium
```

At L1+, add the story tests to gate 2 (L2+: the a11y gate runs inside them):

```yaml
      - name: Build design tokens
        run: just tokens

      - name: Story tests (play functions + a11y, via @storybook/addon-vitest)
        run: just test-stories

      - name: Build Storybook (artifact, visual-regression input)
        run: just build-storybook

      # The view-layer purity audit (/fff:audit --type ui) is a skill: same status as
      # gate 4. Not run in CI until a headless entry point exists; run it locally.
```

At L3, add `just test-visual` (visual regression against the built story set) if the project opted into it.

## Template additions (L3)

Add mutation testing and the RID audit on a schedule (see `justfile` for the cadence rule — mutate is not in check-all; runs weekly here):

```yaml
  mutation-weekly:
    runs-on: ubuntu-latest
    if: github.event_name == 'schedule'
    steps:
      - uses: actions/checkout@v7
      - uses: pnpm/action-setup@v6
      - uses: actions/setup-node@v7
        with: { node-version: '24', cache: 'pnpm' }
      - uses: extractions/setup-just@v4
      - run: pnpm install --frozen-lockfile
      - name: Mutation testing
        run: just mutate
      - name: RID audit (specdrive)
        run: just spec-audit
```

And in the workflow trigger:
```yaml
on:
  schedule:
    - cron: '0 6 * * 1'   # Mondays 06:00 UTC
```

## Other stacks

The gate steps are identical on every stack, because they are `just` recipes. Only the setup steps change:

| Stack | Setup steps (replace pnpm/action-setup, setup-node and `pnpm install`) |
|---|---|
| TypeScript | `pnpm/action-setup@v6`, `actions/setup-node@v7` (Node 24, `cache: pnpm`), `pnpm install --frozen-lockfile` |
| Python | `astral-sh/setup-uv@v10`, then `just dev-install` |
| Java | `actions/setup-java@v6` (with `distribution` and `java-version`), then `just dev-install` |
| Rust | the project's Rust toolchain action (or `rustup` preinstalled on the runner), then `just dev-install` |

Every stack keeps `extractions/setup-just@v4`.

specdrive (`just spec-audit`) is the **same tool** on every stack — a language-agnostic CLI run via npm. On a Python (or Java/Rust) project the weekly L3 job needs a Node setup step so `npx specdrive` resolves:

```yaml
  mutation-weekly:                       # Python L3 weekly job
    runs-on: ubuntu-latest
    if: github.event_name == 'schedule'
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v10
      - uses: actions/setup-node@v7       # needed for npx specdrive
        with: { node-version: '24' }
      - uses: extractions/setup-just@v4
      - run: just dev-install
      - name: Mutation testing
        run: just mutate
      - name: RID audit (specdrive)
        run: just spec-audit
```

## Branch protection

Require all gate jobs to pass on `main`. Tell the user to apply via GitHub UI or:
```bash
gh api -X PUT repos/<org>/<repo>/branches/main/protection \
  -f required_status_checks='{"strict":true,"contexts":["gate-1-structure","gate-2-correctness","gate-3-coverage","gate-4-maintainability"]}'
```

Don't run this automatically. Branch protection is a permissions-sensitive change.

## Idempotency

- Re-running detects existing `ffflow-ci.yml`. Offers diff against the level-appropriate template; user confirms.
- Custom workflows the user added stay untouched.

## Notes

- Thresholds live in the justfile recipes and tool configs (from the stack skill's dimension YAML), not in the workflow.
- CI calls recipes, never tools directly. A workflow that runs `pnpm prettier --check` drifts from the hook that runs `just format-check`.
- Mutation gates run on a schedule, not every PR. Expensive checks should be amortized.

## Anti-patterns

- Hardcoding L3 tools into every level's workflow. Use level branches.
- Running every check every PR. Mutation testing belongs on a weekly cron.
- Failing PRs on `low` severity audit findings. Default the gate to `medium` or higher, once audits run in CI.
- Touching branch protection without confirmation.
- Calling a tool or a skill that doesn't exist as a CLI command (`pnpm dlx claude-code --ci /audit`, `run: /fff:audit`). A skill runs inside Claude Code; a workflow step runs a shell.
- Pinning `version:` on `pnpm/action-setup` alongside a `packageManager` field. Two sources of truth; they drift.
