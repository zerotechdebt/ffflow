---
name: compose
port: runtime
ffflow: ">=0.5.0"
provides: [dev-env, dev-up, dev-down, seed]
---
# Local runtime — Docker Compose, one stack per worktree

Implements the local-runtime port for `runtime.kind: compose` in `.ffflow/stack.yaml`. Each worktree (see the `worktrees` skill) gets its own compose project, host ports and database name, derived from its directory, so `work-fanout` can run several worktrees' services at once without collisions.

## Identity per worktree

| Value | Main checkout | Worktree `worktrees/task-101` of repo `myapp` |
|---|---|---|
| `COMPOSE_PROJECT_NAME` | `myapp` | `myapp-task-101` |
| `FFFLOW_PORT_OFFSET` | `0` (default ports) | `10 × (1 + cksum(name) mod 500)`: a stable block of 10 ports |
| Each port in `runtime_ports` | its default | default + offset |
| `FFFLOW_DB_NAME` | `myapp` | `myapp_task_101` |

The offset is a hash, so two worktrees can collide (about 1 in 500 per pair). Set `FFFLOW_PORT_OFFSET` in the environment to override it.

## Recipes

```just
# Host ports the compose file publishes, as NAME=default; each worktree shifts them by its offset
runtime_ports := "APP_PORT=8000 DB_PORT=5432"

# Print this worktree's runtime identity as shell exports: eval "$(just dev-env)"
dev-env:
    #!/usr/bin/env bash
    set -euo pipefail
    top=$(cd "$(git rev-parse --show-toplevel)" && pwd -P)
    main=$(cd "$(git rev-parse --git-common-dir)/.." && pwd -P)
    slug() { printf %s "$1" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9_-' '-'; }
    repo=$(slug "$(basename "$main")")
    if [ "$top" = "$main" ]; then name=$repo; off=0
    else name="$repo-$(slug "$(basename "$top")")"; off=$(( ( $(printf %s "$name" | cksum | cut -d' ' -f1) % 500 + 1 ) * 10 )); fi
    off=${FFFLOW_PORT_OFFSET:-$off}
    echo "export COMPOSE_PROJECT_NAME=$name"
    echo "export FFFLOW_PORT_OFFSET=$off"
    echo "export FFFLOW_DB_NAME=${name//-/_}"
    for p in {{runtime_ports}}; do echo "export ${p%%=*}=$(( ${p#*=} + off ))"; done

# Start this worktree's services (own compose project, ports and database), wait for health, then seed
dev-up:
    #!/usr/bin/env bash
    set -euo pipefail
    eval "$(just dev-env)"
    echo "runtime: compose project=$COMPOSE_PROJECT_NAME ports+$FFFLOW_PORT_OFFSET db=$FFFLOW_DB_NAME (from .ffflow/stack.yaml)" >&2
    docker compose up -d --wait
    just seed

# Stop this worktree's services; `just dev-down --volumes` also drops its data
dev-down *ARGS:
    #!/usr/bin/env bash
    set -euo pipefail
    eval "$(just dev-env)"
    docker compose down "$@"

# Load seed data into this worktree's database; idempotent, because dev-up runs it every time
seed:
    <project's seed command, connecting to localhost:$DB_PORT / $FFFLOW_DB_NAME>
```

`dev-up` and `dev-down` export the identity before calling compose, and `seed` inherits it. Anything else that talks to the stack (the app's dev server, a test run) takes the same values: `eval "$(just dev-env)"` in the shell first.

## Compose file conventions

The compose file reads the identity from the environment, with the main checkout's values as defaults:

```yaml
# compose.yaml
services:
  db:
    image: postgres:17
    environment:
      POSTGRES_DB: ${FFFLOW_DB_NAME:-myapp}
      POSTGRES_PASSWORD: dev
    ports: ["${DB_PORT:-5432}:5432"]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 2s
  app:
    build: .
    environment:
      DATABASE_URL: postgres://postgres:dev@db:5432/${FFFLOW_DB_NAME:-myapp}
    ports: ["${APP_PORT:-8000}:8000"]
    depends_on: { db: { condition: service_healthy } }
```

- Only **host** ports shift; container ports stay fixed, so service-to-service URLs don't change.
- No top-level `name:` and no `container_name:`. Either pins a name, and every worktree then fights over the same containers.
- Volumes are named, not bind-mounted to a shared host path; compose prefixes them with the project name, so each worktree's data is separate.
- Every published port appears in `runtime_ports`, or it won't shift.

## Rules

- **The worktree directory decides the identity.** No per-worktree config to write or forget.
- **`seed` is idempotent.** Upserts or "insert if empty"; `dev-up` runs it on every start.
- **`dev-down` before removing a worktree.** Otherwise its containers and volumes outlive it (see `worktrees`).
- **Local only.** CI provides its own services; these recipes are not gates.
