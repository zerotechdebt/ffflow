---
name: ci-gates
description: GitHub Actions workflow templates for FFFlow projects — runs level-appropriate quality gates as PR checks by calling the same justfile recipes as the git hooks. Branch triggers follow the branch model; test tiers add merge and nightly workflows; compliance scans upload evidence on merge and promotion.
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

- `.ffflow/config.yaml` — level, stack; optional `branches` (trunk, pr_base, promotion) and `test_tiers`.
- `.ffflow/stack.yaml` — optional `justfile_maturity` and `compliance`.
- The project's justfile — which optional recipes exist (`check-architecture`, `check-docs`, `test-tier`, Tier 2 scanners).
- Optional `--workflow-file <path>` to override default `.github/workflows/ffflow-ci.yml`.

## Outputs

- `.github/workflows/ffflow-ci.yml` (PR checks) written or updated.
- `.github/workflows/ffflow-merge.yml` (merge and promotion) when `test_tiers` is set, `branches.promotion.kind` isn't `none`, or `justfile_maturity` ≥ 2.
- `.github/workflows/ffflow-nightly.yml` when `test_tiers` is set.
- Optional: branch protection guidance for the user to apply manually (this skill doesn't `gh repo edit` settings).

## Branch model

Trigger branches come from `branches` in `.ffflow/config.yaml`, never from the template:

| Placeholder | Value | Default |
|---|---|---|
| `<pr_base>` | `branches.pr_base` | `branches.trunk`, else `main` |
| `<trunk>` | `branches.trunk` | `main` |
| `<promotion.to>` | `branches.promotion.to` (kind `merge`) | — |
| `<tag_pattern>` | `branches.promotion.tag_pattern` (kind `tag`) | `v*` |

With no `branches` key, every placeholder is `main` and the workflows match pre-0.5.0. When a value comes from config, say so before writing: `branch model: trunk=integ, pr_base=integ (from .ffflow/config.yaml)`.

## Gate model

Four gates, but only the ones active at the project's level run.

| Gate | What it checks | Recipes | Active at level |
|---|---|---|---|
| 1. Structure | format, lint (incl. complexity), typecheck | `format-check`, `lint-check`, `typecheck` | L0+ |
| 2. Correctness | unit tests, spec tests (if L2+) | `test`, `spec-test` | L0+ |
| 3. Coverage | unit coverage threshold, spec coverage at L2+ | `coverage`, `spec-coverage` | L0+ |
| 4. Maintainability | FFFlow audits (stub until a headless entry point exists); mutation tests (L3, weekly) | `mutate`, `spec-audit` | L1+ |

Gates use the check-only recipes. `format` and `lint` rewrite files and never run in CI.

**Mechanical audit checks** run in gate 1 at every level, each only when its recipe exists in the project's justfile: `check-architecture` (layer rules) and `check-docs` (CLAUDE.md drift; needs full history, so gate 1 checks out with `fetch-depth: 0`). They're the deterministic part of `/fff:audit`; the judgement audit is still the gate-4 stub. See the `audit` skill for their contracts.

**Gate 2 with test tiers.** Without `test_tiers`, gate 2 runs `just test`, the full unit suite, as before. With it, gate 2 runs `just test-tier pr`, and the merge and nightly workflows run the rest (below).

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
    branches: [<pr_base>]
  push:
    branches: [<trunk>]        # drop this trigger when test_tiers is set: ffflow-merge.yml covers trunk

jobs:
  gate-1-structure:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { fetch-depth: 0 }            # check-docs and affected read history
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
      - name: Layer rules (check-architecture, when the recipe exists)
        run: if just --summary | tr ' ' '\n' | grep -qx check-architecture; then just check-architecture; else echo "no check-architecture recipe"; fi
      - name: CLAUDE.md drift (check-docs, when the recipe exists)
        run: if just --summary | tr ' ' '\n' | grep -qx check-docs; then just check-docs; else echo "no check-docs recipe"; fi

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
        run: just test                      # with test_tiers: just test-tier pr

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

## Test tiers: merge and nightly workflows

With `test_tiers` in `.ffflow/config.yaml` (see the `justfile` skill's `test-tiers` cartridge), the PR runs only the `pr` tier. **The full suite must still run somewhere:** every tier has to appear in `merge` or `nightly`, and `nightly: all` is the simple guarantee. Without `test_tiers`, none of this applies: the PR workflow runs the full `test`, as before.

`.github/workflows/ffflow-nightly.yml`:

```yaml
name: FFFlow nightly

on:
  schedule:
    - cron: '0 5 * * *'     # daily 05:00 UTC
  workflow_dispatch: {}

jobs:
  tests-nightly:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { ref: <trunk> }
      - <stack setup steps (see Other stacks)>
      - uses: extractions/setup-just@v4
      - name: Nightly test tier
        run: just test-tier nightly
```

## Merge and promotion workflow

`.github/workflows/ffflow-merge.yml` runs on every push to trunk and on every promotion. Promotion follows `branches.promotion`: a push to `promotion.to` (kind `merge`), or a tag matching `tag_pattern` (kind `tag`). Drop the triggers that don't apply.

```yaml
name: FFFlow merge and promotion

on:
  push:
    branches: [<trunk>, <promotion.to>]
    tags: ['<tag_pattern>']

jobs:
  tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { fetch-depth: 0 }
      - <stack setup steps>
      - uses: extractions/setup-just@v4
      - name: Merge test tier         # only when test_tiers.run.merge exists; otherwise drop this step
        if: github.ref == 'refs/heads/<trunk>'
        run: just test-tier merge
      - name: Promotion gate (branches.promotion.requires, on the promoted commit)
        if: github.ref != 'refs/heads/<trunk>'
        run: |
          just test-tier all          # `full-suite`
          # one `just <name>` line per other entry in branches.promotion.requires

  compliance:                          # justfile_maturity >= 2
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { fetch-depth: 0 }      # gitleaks reads history
      - <stack setup steps>
      - uses: extractions/setup-just@v4
      - <install gitleaks (and syft, where sbom uses it)>
      - name: Scans with evidence      # each scanner only when its recipe exists
        run: |
          for r in vulns licenses secrets sbom; do
            if just --summary | tr ' ' '\n' | grep -qx "$r"; then just "$r"; else echo "::notice::no $r recipe; skipped (add it with /fff:stack-init upgrade $r)"; fi
          done
      - uses: actions/upload-artifact@v7
        if: always()
        with:
          name: compliance-evidence-${{ github.sha }}
          path: <compliance.evidence_dir>/

  deploy-prod:                         # only when deploy.target is set and this is a promotion
    if: github.ref != 'refs/heads/<trunk>'
    needs: [tests, compliance]
    runs-on: ubuntu-latest
    environment: production            # required reviewers here are the approval (approval: required)
    steps:
      - uses: actions/checkout@v7
      - <stack setup steps, cloud auth (OIDC; see the target file)>
      - uses: extractions/setup-just@v4
      - name: Deploy
        env: { DEPLOY_CONFIRM: 'deploy to prod' }
        run: just deploy prod
```

- **The promotion gate runs on the promoted commit.** The `tests` job checks out the tag or the release-branch head, so `branches.promotion.requires` passes on exactly what ships, not on an earlier trunk build. `full-suite` means `just test-tier all` (plain `just test` without tiers); any other entry means `just <name>`.
- **Approval** (`branches.promotion.approval: required`): for kind `tag`, create a GitHub environment (here `production`) with required reviewers; the `deploy-prod` job waits for them. For kind `merge`, require PR review on `promotion.to` with branch protection. `approval: none`: drop `environment:`. This skill doesn't create environments or protection rules; tell the user what to set.
- **Evidence.** With `compliance.evidence_dir` set, each scan writes its report under `<evidence_dir>/<tag-or-sha>/` and the job uploads that folder. It records what the scanners found for that commit. It doesn't by itself satisfy SOC 2 or any other framework; say that if asked.
- **Emit only the steps the config supports.** Write the `Merge test tier` step only when `test_tiers.run.merge` exists; a nightly-only project (every tier in `nightly`) drops it, and the push to trunk runs nothing extra. Never emit a `just test-tier <where>` call for a `run` key the config lacks: in CI `test-tier` fails on an unconfigured tier.
- **gitleaks and syft** aren't preinstalled on GitHub runners. Install pinned release binaries (see each tool's README); for syft, `anchore/sbom-action/download-syft` also works (check its README for the current major).

## Security gate on PRs (justfile_maturity ≥ 2)

Add to `ffflow-ci.yml`. No evidence on PRs: the scans gate the merge, and the merge workflow records evidence.

```yaml
  gate-security:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { fetch-depth: 0 }
      - <stack setup steps>
      - uses: extractions/setup-just@v4
      - <install gitleaks>
      - name: Vulnerabilities
        run: just vulns
      - name: Licences (licenses, or 0.4.4's lic; skipped when neither exists)
        run: |
          if just --summary | tr ' ' '\n' | grep -qx licenses; then just licenses
          elif just --summary | tr ' ' '\n' | grep -qx lic; then just lic
          else echo "::notice::no licenses recipe; licence check skipped (add it with /fff:stack-init upgrade licenses)"; fi
      - name: Secrets (skipped when the recipe doesn't exist)
        run: if just --summary | tr ' ' '\n' | grep -qx secrets; then just secrets; else echo "::notice::no secrets recipe; secret scan skipped (add it with /fff:stack-init upgrade secrets)"; fi
```

Projects whose justfile predates 0.5.0 may have `lic` and no `secrets`. The guards keep this gate green on such a justfile and say what was skipped; `licenses` is the name now, `lic` stays as an alias, and the `licenses-recipe` migration adds both.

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

Require all gate jobs to pass on `<pr_base>`. Tell the user to apply via GitHub UI or:
```bash
gh api -X PUT repos/<org>/<repo>/branches/<pr_base>/protection \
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
- Hard-coding `main` in triggers when `branches` says otherwise.
- Running only the `pr` tier anywhere. Every tier needs a `merge` or `nightly` home.
- Deploying production from a job with no environment approval when `approval: required`.
