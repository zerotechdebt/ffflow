---
name: nx
port: affected
ffflow: ">=0.5.0"
provides: [affected, test-smart]
---
# Affected adapter — Nx

Implements the [affected](../affected.md) contract for an Nx workspace. Prints project names, not paths.

Nx computes affected projects from its project graph. `nx show projects --affected` lists them, and `nx affected -t <target> --base=<base> --head=<head>` runs a target in them. `--base` and `--head` are documented options of `nx show projects`; Nx's examples show them on `nx affected`.

```just
# Print Nx projects affected since the merge base with the PR base
affected:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "affected: adapter=nx (from .ffflow/config.yaml)" >&2
    pnpm exec nx show projects --affected --base="$(just _affected-base)" --head=HEAD

# Run the `test` target in affected Nx projects (dev loop, not CI)
test-smart:
    #!/usr/bin/env bash
    set -euo pipefail
    pnpm exec nx affected -t test --base="$(just _affected-base)" --head=HEAD
```

Notes:
- `--head=HEAD` compares committed work only. To include uncommitted changes, check Nx's docs for how it treats the working tree when `--head` is omitted.
- Nx Cloud and `nx-set-shas` are CI conveniences for picking the base; this recipe takes the base from `.ffflow/config.yaml` instead, so local and CI agree.
- Not on pnpm? Replace `pnpm exec nx` with your package manager's equivalent (`npx nx`).
