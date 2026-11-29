---
name: tier-3-advanced/python
port: justfile
ffflow: ">=0.5.0"
provides: [test-smart, migrate]
---
# Tier 3 production — Python hints

Implements the [Tier 3 production](../tier-3-advanced.md) recipe contract for the Python stack. These are starting hints — Tier 3 recipes are highly project-specific. See the concept file for rules, deploy targets, promotion and per-environment configuration.

```just
# Run the tests affected by changes since the PR base (pytest-testmon picks them; dev loop, not CI)
test-smart:
    #!/usr/bin/env bash
    set -euo pipefail
    changed=$(just affected)   # a failure here fails the recipe, not "no changes"
    if grep -qE '\.py$|^pyproject\.toml$|^uv\.lock$' <<<"$changed"; then
        uv run pytest --testmon
    else
        echo "test-smart: no Python changes since the PR base"
    fi

# Run database migrations forward
migrate:
    uv run alembic upgrade head      # or django migrate, etc.
```

`pytest-testmon` selects tests by what they executed last time, so it catches tests of a changed module that don't live beside it; `affected` decides whether anything relevant changed at all.

`deploy`: see the concept file's target table. The Dockerfile runs `uv build` (or installs from `uv.lock`).
