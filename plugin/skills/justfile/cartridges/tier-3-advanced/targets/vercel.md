---
name: vercel
port: deploy-target
ffflow: ">=0.5.0"
provides: [deploy, vercel-promote]
---
# Deploy target — Vercel

Implements `deploy ENV` from the [Tier 3 concept](../../tier-3-advanced.md) for `deploy.target: vercel`. Builds locally (or in CI) with `vercel build`, uploads the output with `vercel deploy --prebuilt`.

## Environments

| `ENV` | Vercel environment | Flags |
|---|---|---|
| `prod`, `production` | Production | `vercel build --prod`, `vercel deploy --prebuilt --prod` |
| `preview` | Preview | none |
| anything else (`staging`) | a Vercel custom environment of that name | `--environment=<ENV>` on `pull`, `build` and `deploy` |

## Recipe

```just
# Build with the Vercel CLI and deploy the prebuilt output to ENV (prod → --prod; production confirms); prints the URL
deploy ENV: (_deploy-guard ENV)
    #!/usr/bin/env bash
    set -euo pipefail
    case "{{ENV}}" in
      prod|production) pull=production; flags=(--prod) ;;
      preview)         pull=preview;    flags=() ;;
      *)               pull={{ENV}};    flags=(--environment={{ENV}}) ;;
    esac
    vercel pull --yes --environment="$pull" >&2
    vercel build ${flags[@]+"${flags[@]}"}  >&2
    vercel deploy --prebuilt ${flags[@]+"${flags[@]}"}
```

`vercel deploy` prints the deployment URL on stdout, so callers can capture it (`url=$(just deploy staging)`); the pull and build output goes to stderr for that reason.

## Promotion

`vercel promote <deployment-url-or-id>` makes an existing deployment the current production one. Two ways to use it with `branches.promotion`:

- **Deploy on promotion (simple).** The promotion workflow's approved job runs `just deploy prod`.
- **Stage, then promote.** Deploy production without moving domains (`vercel deploy --prebuilt --prod --skip-domain`), check it, then the approved job runs `vercel promote <url>`. Promoting a Preview deployment instead asks for confirmation and creates a new production deployment (`--yes` skips the prompt).

```just
# Make an existing deployment the current production deployment (after the promotion gate passes)
vercel-promote URL:
    vercel promote {{URL}}
```

Notes:
- **CI auth:** pass a token (`--token`, from a repository secret) and link the project; check the Vercel CLI docs for the CI setup (`vercel pull` writes the project settings it needs).
- `--prebuilt` builds without Vercel's System Environment Variables; frameworks that read them at build time need Vercel's own build instead (see `vercel deploy` docs).
- Large outputs: `vercel deploy --prebuilt --archive=tgz` uploads one archive.
- Custom environments are a Vercel plan feature; check availability for your team.

`logs` / `status` hints: `vercel logs <url>` and `vercel inspect <url>`.
