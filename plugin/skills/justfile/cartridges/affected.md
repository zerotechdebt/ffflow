---
name: affected
port: justfile
ffflow: ">=0.5.0"
reads: [affected.adapter, branches.pr_base, branches.trunk]
provides: [_affected-base]
---
# Justfile cartridge: affected graph (port)

## Purpose

`affected` answers "what did this branch change?" once, so `test-smart` and other selective recipes don't each re-derive it, and none of them hard-codes `origin/main`.

## Contract

- **`affected`** prints the changed paths (`git-diff`) or packages/projects (`turborepo`, `nx`), one per line, relative to `branches.pr_base` from `.ffflow/config.yaml` (falls back to `branches.trunk`, then `main`).
- It diffs against the **merge base** of `HEAD` and the PR base: `origin/<base>` when that ref exists, else the local `<base>` branch.
- Nothing changed: empty output, exit `0`. No base ref: exit `2` with a message saying to fetch it.
- Check-only and read-only. It never fetches; CI checkouts that call it need history (`actions/checkout` with `fetch-depth: 0`).

## Config

```yaml
# .ffflow/config.yaml
affected:
  adapter: git-diff        # git-diff (default) | turborepo | nx
```

Absent means `git-diff`. `stack-init` writes the `affected` recipe from the adapter named here; changing the adapter means re-running `stack-init`. A non-default adapter's recipe prints `affected: adapter=<name> (from .ffflow/config.yaml)` to stderr.

## Shared helper

Every adapter uses this. It needs `_pr_base` from the `justfile` skill's Ports section.

```just
# Print the commit that affected diffs against: the merge base of HEAD and the PR base
_affected-base:
    #!/usr/bin/env bash
    set -euo pipefail
    b=$(just _pr_base)
    ref=$(git rev-parse -q --verify "origin/$b" || git rev-parse -q --verify "$b" || true)
    [ -n "$ref" ] || { echo "affected: no ref for '$b' (run: git fetch origin $b)" >&2; exit 2; }
    git merge-base "$ref" HEAD
```

## Adapters

| `affected.adapter` | Prints | Detail file |
|---|---|---|
| `git-diff` (default) | changed paths, committed or not | [`affected/git-diff.md`](affected/git-diff.md) |
| `turborepo` | changed workspace packages plus their dependents | [`affected/turborepo.md`](affected/turborepo.md) |
| `nx` | affected Nx projects | [`affected/nx.md`](affected/nx.md) |

Each adapter file also gives the matching `test-smart` body. Adding an adapter = add one file in `affected/`; do not edit this concept file.

## Consumers

- `test-smart` (Tier 3): runs the tests for what `affected` reports. The per-language `tier-3-advanced/` files map paths to tests; the turborepo and nx adapters replace `test-smart` with the tool's own affected run.
- Polyglot roots: `just affected | cut -d/ -f1 | sort -u` names the touched subprojects; pair with Tier 4's `match`.

## Rules

- **One source for the base.** Recipes call `_affected-base` or `affected`; none names a branch.
- **`affected` is for selection, never for skipping a gate.** CI's gates run per `test_tiers` (see [`test-tiers.md`](test-tiers.md)), not per `affected`.
- **Deleted paths are listed.** Consumers filter what they can't run (`[ -e "$f" ]`).

## Anti-patterns

- `git diff origin/main` in a recipe. The base is config.
- Fetching inside `affected`. It makes a read-only query hit the network; fetch in CI's checkout step instead.
- Using `affected` to decide which CI gates run on a PR. A change can break code it doesn't touch.
