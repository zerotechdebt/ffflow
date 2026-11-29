---
name: k8s-gcp
port: deploy-target
ffflow: ">=0.5.0"
provides: [deploy]
---
# Deploy target — Kubernetes on GCP (GKE + Artifact Registry)

Implements `deploy ENV` from the [Tier 3 concept](../../tier-3-advanced.md) for `deploy.target: k8s-gcp`. A starting hint: cluster, namespace, manifests and IAM are the project's own.

## Per-environment file

`.ffflow/env/<env>.yaml`:

```yaml
context: gke-prod-us-east1                                # kubectl context for this env's cluster
namespace: myapp
image_repo: us-east1-docker.pkg.dev/myorg/myapp/myapp     # Artifact Registry image path
deployment: myapp                                         # Deployment and container name (default myapp)
```

## Recipe

```just
# Build and push the image to Artifact Registry, then roll it out on GKE (ENV required; production confirms)
deploy ENV: (_deploy-guard ENV)
    #!/usr/bin/env bash
    set -euo pipefail
    envf=".ffflow/env/$1.yaml"   # $1 passed _deploy-guard's name check
    ctx=$(just _yaml "$envf" context); ns=$(just _yaml "$envf" namespace); repo=$(just _yaml "$envf" image_repo)
    app=$(just _yaml "$envf" deployment); app=${app:-myapp}
    [ -n "$ctx" ] && [ -n "$repo" ] || { echo "deploy: $envf needs context and image_repo" >&2; exit 2; }
    image="$repo:$(git rev-parse --short=12 HEAD)"
    docker build -t "$image" .
    docker push "$image"
    kubectl --context="$ctx" -n "${ns:-default}" set image "deployment/$app" "$app=$image"
    kubectl --context="$ctx" -n "${ns:-default}" rollout status "deployment/$app" --timeout=5m
```

Notes:
- **Registry auth** is one-time per machine: `gcloud auth configure-docker <region>-docker.pkg.dev`. In CI, authenticate with Workload Identity Federation (`google-github-actions/auth`; see its README) rather than a key file.
- **Images are tagged by commit**, never `:latest`, so `set image` always changes the pod spec and a rollback is `kubectl rollout undo`.
- **Migrations** run before the rollout, as a Kubernetes Job from the same image (or `just migrate` against the env's database from CI). Keep them idempotent (concept file).
- The container in the Deployment is assumed to share the Deployment's name. If not, set it in the `set image` argument.
- Helm or Kustomize projects replace the two `kubectl` lines with `helm upgrade --set image.tag=…` or `kustomize edit set image` + `kubectl apply -k`.

`logs` / `status` hints: `kubectl --context=<ctx> -n <ns> logs deployment/<app> -f` and `kubectl … get deploy,pods`.
