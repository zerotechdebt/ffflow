---
name: tier-3-advanced/typescript
port: justfile
ffflow: ">=0.5.0"
provides: [test-smart, migrate]
---
# Tier 3 production — TypeScript hints

Implements the [Tier 3 production](../tier-3-advanced.md) recipe contract for the TypeScript stack. These are starting hints — Tier 3 recipes are highly project-specific. See the concept file for rules, deploy targets, promotion and per-environment configuration.

```just
# Run unit tests related to files changed since the PR base (vitest --changed; dev loop, not CI)
test-smart:
    #!/usr/bin/env bash
    set -euo pipefail
    base=$(just _affected-base)
    pnpm vitest run {{unit_projects}} --changed "$base"

# Run database migrations forward
migrate:
    pnpm prisma migrate deploy
```

`vitest --changed <ref>` follows the import graph from changed files, so it takes the base commit rather than the path list. Turborepo or Nx monorepos use their adapter's `test-smart` instead (see [`../affected.md`](../affected.md)).

`deploy`: see the concept file's target table. Container targets build in the Dockerfile (`pnpm build`); `vercel` builds with `vercel build`.
