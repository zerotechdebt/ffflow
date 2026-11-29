---
name: tier-3-advanced
port: justfile
ffflow: ">=0.5.0"
provides: [test-smart, deploy, promote, migrate, logs, status]
---
# Justfile cartridge: Tier 3 — production patterns

## Purpose

Add Tier 3 justfile recipes — production deployment, promotion, database migrations, observability, and a per-worktree local runtime. Adopted by projects with deployed services and databases.

These are highly project-specific. The skill provides shape and conventions; each project fills in the details.

## Recipes

```just
# Run tests for what changed since the PR base (via `affected`; dev loop, not CI)
test-smart:
    <map `just affected` output to a targeted test run>

# Deploy to an environment (env required as arg; production asks for confirmation)
deploy ENV: (_deploy-guard ENV)
    <target body from targets/<deploy.target>.md>

# Promote trunk to production per branches.promotion in .ffflow/config.yaml
promote VERSION='':
    <see Promotion below>

# Run database migrations forward
migrate:
    <stack-specific migration tool>

# Stream service logs (env arg, defaults to local)
logs ENV='local':
    <kubectl logs / docker logs / cloud-provider tool>

# Service status / health (env arg, defaults to local)
status ENV='local':
    <kubectl get / docker ps / cloud-provider tool>
```

`test-smart` takes its changed set from the [affected](affected.md) port, so no recipe names a branch.

## Per-language hints

The per-stack files carry `test-smart` and `migrate` hints. They live in one file per stack under `tier-3-advanced/`. Load only the file for the stack you're activating.

| Stack | Detail file |
|---|---|
| Python | [`tier-3-advanced/python.md`](tier-3-advanced/python.md) |
| TypeScript | [`tier-3-advanced/typescript.md`](tier-3-advanced/typescript.md) |
| Java | [`tier-3-advanced/java.md`](tier-3-advanced/java.md) |

Rust hints are not yet written; the recipe shape and rules above apply unchanged (`cargo nextest run` filtered by `just affected`, `cargo sqlx migrate run` or similar). Adding a stack = add one file in `tier-3-advanced/`; do not edit this concept file.

## Deploy targets

`deploy` is the deploy-target port. The target comes from `.ffflow/stack.yaml`:

```yaml
deploy:
  target: none               # none | k8s-gcp | ecs-aws | vercel
  environments: [staging, prod]
```

Absent or `none`: no `deploy` recipe is required, as before. Otherwise `stack-init` writes the `deploy` body from the target's file:

| `deploy.target` | Detail file |
|---|---|
| `k8s-gcp` | [`tier-3-advanced/targets/k8s-gcp.md`](tier-3-advanced/targets/k8s-gcp.md) — image to Artifact Registry, rollout on GKE |
| `ecs-aws` | [`tier-3-advanced/targets/ecs-aws.md`](tier-3-advanced/targets/ecs-aws.md) — image to ECR, task definition, ECS service, migrations as a one-off task |
| `vercel` | [`tier-3-advanced/targets/vercel.md`](tier-3-advanced/targets/vercel.md) — `vercel build` + `vercel deploy --prebuilt`, `vercel promote` |

The Dockerfile does the language build (`uv build`, `pnpm build`, `mvn package`), so container targets are the same on every stack. Adding a target = add one file in `targets/`.

### Guard

Every target's `deploy` depends on this guard. It refuses a malformed environment name, refuses one not listed in `deploy.environments` (exact match, flow or block list), and makes production explicit. Needs `set positional-arguments` and `_yaml` from the `justfile` skill's Ports section; target bodies read the environment as `"$1"`, never `{{ENV}}`.

```just
# Refuse environments not in deploy.environments; production needs typed confirmation (or DEPLOY_CONFIRM in CI)
_deploy-guard ENV:
    #!/usr/bin/env bash
    set -euo pipefail
    env=$1
    [[ $env =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || { echo "deploy: invalid environment name '$env'" >&2; exit 2; }
    envs=$(just _yaml .ffflow/stack.yaml deploy.environments list)
    if [ -n "$envs" ] && ! grep -qxF -- "$env" <<<"$envs"; then
        echo "deploy: unknown environment '$env' (deploy.environments: $(paste -sd' ' - <<<"$envs"))" >&2; exit 2
    fi
    case "$env" in
      prod|production)
        [ "${DEPLOY_CONFIRM:-}" = "deploy to $env" ] && exit 0
        [ -t 0 ] || { echo "deploy: $env needs DEPLOY_CONFIRM='deploy to $env' when not interactive" >&2; exit 1; }
        read -r -p "Type 'deploy to $env' to continue: " confirm
        [ "$confirm" = "deploy to $env" ] || { echo "Aborted." >&2; exit 1; } ;;
    esac
```

In CI, the job that deploys production sets `DEPLOY_CONFIRM` and runs under a GitHub environment, whose required reviewers are the approval (see `ci-gates`).

## Promotion

`promote` moves trunk toward production per `branches.promotion` in `.ffflow/config.yaml`:

| `kind` | What `promote` does | Where the approval lives |
|---|---|---|
| `none` (default) | refuses; deploy with `just deploy <env>` | — |
| `merge` | opens a PR from `branches.trunk` into `promotion.to` | PR review on `to` (branch protection) |
| `tag` | tags `origin/<trunk>` with `VERSION` (must match `tag_pattern`) and pushes the tag | the GitHub environment on the promotion workflow's deploy job, when `approval: required` |

Either way, the promoted commit then runs the gates in `promotion.requires` (see [`test-tiers.md`](test-tiers.md)) in `ci-gates`' promotion workflow, before anything deploys.

```just
# Promote trunk per branches.promotion: merge → PR into the release branch; tag → push VERSION as a tag
promote VERSION='':
    #!/usr/bin/env bash
    set -euo pipefail
    cfg=.ffflow/config.yaml version=$1
    kind=$(just _yaml $cfg branches.promotion.kind); kind=${kind:-none}
    trunk=$(just _yaml $cfg branches.trunk); trunk=${trunk:-main}
    case "$kind" in
      none) echo "promote: branches.promotion.kind is none; deploy with 'just deploy <env>'" >&2; exit 2 ;;
      merge)
        to=$(just _yaml $cfg branches.promotion.to)
        [ -n "$to" ] || { echo "promote: set branches.promotion.to" >&2; exit 2; }
        echo "promotion: merge $trunk into $to (from $cfg)" >&2
        gh pr create --base "$to" --head "$trunk" --title "Promote $trunk to $to" \
          --body "Promotion. Gates on the promoted commit: $(just _yaml $cfg branches.promotion.requires)" ;;
      tag)
        pat=$(just _yaml $cfg branches.promotion.tag_pattern); pat=${pat:-v*}
        [ -n "$version" ] || { echo "promote: tag promotion needs a version, e.g. just promote v1.2.3" >&2; exit 2; }
        git check-ref-format "refs/tags/$version" && [[ $version != -* ]] || { echo "promote: '$version' isn't a valid tag name" >&2; exit 2; }
        case "$version" in $pat) ;; *) echo "promote: $version doesn't match tag_pattern $pat" >&2; exit 2 ;; esac
        echo "promotion: tag $version on origin/$trunk (from $cfg)" >&2
        git fetch -q origin "$trunk"
        git tag -a "$version" -m "Promote $version" "origin/$trunk"
        git push origin "refs/tags/$version" ;;
      *) echo "promote: unknown branches.promotion.kind '$kind'" >&2; exit 2 ;;
    esac
```

`promote` never deploys by itself. The deploy follows from the merge or tag, in CI, after the promoted commit's gates pass.

## Local runtime

`runtime.kind: compose` in `.ffflow/stack.yaml` adds `dev-up`, `dev-down`, `dev-env` and `seed`, which give each worktree its own compose project, host ports and database name, so parallel worktrees don't collide. Recipes and the compose-file conventions: [`tier-3-advanced/runtime/compose.md`](tier-3-advanced/runtime/compose.md). Absent or `none`: no runtime recipes.

## Rules

- **`deploy` always takes an explicit env arg.** Never default to prod. Production asks for typed confirmation, or `DEPLOY_CONFIRM` in an approved CI job.
- **`promote` follows `branches.promotion`**, and the promoted commit passes `promotion.requires` before it deploys.
- **`migrate` is one-way forward.** Rollback is a separate `migrate-rollback` recipe; `migrate` itself only moves forward.
- **`test-smart` is for the dev loop.** CI runs `just test-tier pr` (with `test_tiers`) or the full `test` (without). Neither uses `affected` to skip work.
- **`logs` and `status` accept env args.** Default to local for safety.

## Per-environment configuration

`.ffflow/env/<env>.yaml` holds the target's per-environment values (flat keys; each target file lists its own):

```yaml
context: gke-prod-us-east1
namespace: myapp
image_repo: us-east1-docker.pkg.dev/myorg/myapp/myapp
```

Recipes read this file with `_yaml` when `ENV` is set. No secrets here: credentials come from the CLI's own login or CI secrets.

## Anti-patterns

- `deploy` recipes that hardcode the env. Always parameterize.
- A `deploy ENV='prod'` default, or a production path that skips the guard.
- Recipes that pipe sensitive output to logs. Redact before logging.
- `migrate` recipes that run on every deploy without idempotency. Migrations must be idempotent.
- Using `kubectl exec` from recipes for "quick fixes." That's an ops decision, not a build recipe.
- Deploying production from a laptop when `branches.promotion` is set. Promote, and let the gated workflow deploy.

## Friction addressed

- Hand-typed deploy commands that drift across environments.
- "Which env was that staged on?" — recipe + env arg makes it discoverable.
- Migrations forgotten in PRs that change schemas.
- Parallel worktrees fighting over port 5432.
