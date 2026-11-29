---
name: turborepo
port: affected
ffflow: ">=0.5.0"
provides: [affected, test-smart]
---
# Affected adapter — Turborepo

Implements the [affected](../affected.md) contract for a Turborepo monorepo. Prints package names, not paths.

Turborepo's git filter selects packages changed in a range: `--filter=[<from commit>]` selects the changed packages, and a leading `...` (`--filter=...[<commit>]`) adds everything that depends on them. `turbo ls` lists packages and takes the same `--filter`. Its `--affected` flag means `--filter=...[main...HEAD]`, with the base overridable through `TURBO_SCM_BASE`; the recipes below pass the base explicitly instead, so the branch comes from `.ffflow/config.yaml`.

```just
# Print workspace packages changed since the merge base with the PR base, plus their dependents (Turborepo)
affected:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "affected: adapter=turborepo (from .ffflow/config.yaml)" >&2
    base=$(just _affected-base)
    pnpm exec turbo ls --filter="...[$base]" --output=json \
      | python3 -c 'import json, sys; print("\n".join(p["name"] for p in json.load(sys.stdin)["packages"]["items"]))'

# Run `test` in changed packages and their dependents (Turborepo; dev loop, not CI)
test-smart:
    #!/usr/bin/env bash
    set -euo pipefail
    pnpm exec turbo run test --filter="...[$(just _affected-base)]"
```

Notes:
- Turborepo doesn't document the JSON shape of `turbo ls --output=json`. The recipe reads `packages.items[].name`; check it against your version's output before relying on it.
- Whether uncommitted changes count is Turborepo's decision, not this recipe's; check its docs.
- A checkout too shallow for the comparison makes Turborepo treat every package as changed. In CI, check out with `fetch-depth: 0`.
- Not on pnpm? Replace `pnpm exec turbo` with your package manager's equivalent (`npx turbo`, `yarn turbo`).
