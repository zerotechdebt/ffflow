---
name: test-tiers
port: justfile
ffflow: ">=0.5.0"
provides: [test-tier]
---
# Justfile cartridge: test tiers (port)

## Purpose

Name the project's test speed classes once, and say where each one runs: on the laptop, on every PR, on merge, nightly. Hooks, CI, `tdd-loop` and `work-issue` then call `just test-tier <where>` and never need to know which suites a project has.

## Config

```yaml
# .ffflow/config.yaml
test_tiers:
  tiers:                         # tier name → the recipe that runs it
    unit: test
    integration: integration-test
    e2e: e2e-test
  run:                           # where each tier runs: a list, or `all`
    local: [unit]
    pr: [unit, integration]
    merge: [unit, integration, e2e]
    nightly: all
```

Tier names are the project's. Each maps to an ordinary recipe, often one that already exists (`test`, Tier 1's `integration-test`). Lists may be flow (`[a, b]`) or block (`- a`); mappings must be block style.

Every `run` key is optional. A project with no `merge` tier (nightly-only, say) simply leaves it out: `ci-gates` then emits no merge-workflow test step.

**Absent `test_tiers` means today's behavior:** `test-tier` runs `test` wherever it's called, and CI runs the full `test` on every PR.

## Recipe

Needs `set positional-arguments` and the `_yaml` helper from the `justfile` skill's Ports section.

```just
# Run test tier TIER (local | pr | merge | nightly | all) per test_tiers in .ffflow/config.yaml; plain `test` when unset
test-tier TIER:
    #!/usr/bin/env bash
    set -euo pipefail
    cfg=.ffflow/config.yaml tier=$1
    if ! grep -qs '^test_tiers:' "$cfg"; then just test; exit 0; fi
    if [ "$tier" = all ]; then names=$(just _yaml "$cfg" test_tiers.tiers keys)
    else
        if ! just _yaml "$cfg" test_tiers.run keys | grep -qxF -- "$tier"; then
            have=$(just _yaml "$cfg" test_tiers.run keys | paste -sd' ' -)
            echo "test-tier: '$tier' isn't configured: $cfg has no test_tiers.run.$tier (configured: ${have:-none}, plus all)" >&2
            [ -z "${CI:-}" ] || exit 2   # CI asked for a tier that doesn't exist
            echo "test-tier: running plain 'just test' instead" >&2; just test; exit 0
        fi
        if [ "$(just _yaml "$cfg" "test_tiers.run.$tier")" = all ]; then names=$(just _yaml "$cfg" test_tiers.tiers keys)
        else names=$(just _yaml "$cfg" "test_tiers.run.$tier" list); fi
    fi
    names=$(echo $names)
    [ -n "$names" ] || { echo "test-tier: tier '$tier' selects nothing" >&2; exit 2; }
    echo "test tiers: $tier runs ${names// /, } (from $cfg)" >&2
    for n in $names; do
        r=$(just _yaml "$cfg" "test_tiers.tiers.$n")
        [ -n "$r" ] || { echo "test-tier: tier '$n' has no recipe under test_tiers.tiers" >&2; exit 2; }
        echo "== $n: just $r" >&2
        just "$r"
    done
```

`all` is always a valid argument: every tier under `tiers`, in file order. It is what the `full-suite` gate runs.

An argument with no `run` entry prints which ones are configured. In CI (`CI` set, as GitHub Actions does) it then exits 2, since a workflow asked for a tier that doesn't exist; locally it runs plain `test`, so the local gate never passes on nothing.

## Where each tier runs

| `run` key | Called by |
|---|---|
| `local` | `tdd-loop` / `work-issue`'s local gate before a PR |
| `pr` | `ci-gates`' PR workflow, gate 2 (replaces `just test`) |
| `merge` | `ci-gates`' merge workflow, on each push to `branches.trunk` |
| `nightly` | `ci-gates`' nightly workflow (scheduled) |

## Rules

- **The full suite still runs somewhere.** With tiers, the PR job runs only the `pr` tier, so every tier under `tiers` must appear in `merge` or `nightly`. `nightly: all` is the simple way to guarantee it. A tier nothing runs is a `stack-assess` finding.
- **Promotion runs on the promoted commit.** `branches.promotion.requires` names the gates the promoted commit must pass. `full-suite` means `just test-tier all`; any other name means `just <name>`. `ci-gates`' promotion job runs them on the exact commit being promoted, not on an earlier trunk build.
- **`local` should be a subset of `pr`.** What the laptop skips, the PR catches; what the PR skips, merge or nightly catches.
- **`coverage` is unchanged.** It measures `test`. Tiers choose which suites run, not how coverage is computed.
- **Tier recipes are check-only**, like every gate.

## Anti-patterns

- A tier that only runs `local`. Nothing in CI would ever catch its failures.
- Dropping `e2e` from `pr` with no `merge` or `nightly` entry. The suite quietly stops running.
- Putting `mutate` in a tier. Mutation testing has its own cadence (see the `justfile` skill's rule).
- Calling the tier recipes directly from CI (`just e2e-test`). Call `just test-tier <where>`, so the config stays the one place that decides.
