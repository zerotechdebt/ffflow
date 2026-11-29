---
name: ecs-aws
port: deploy-target
ffflow: ">=0.5.0"
provides: [deploy]
---
# Deploy target — ECS on AWS (ECR + Fargate + RDS)

Implements `deploy ENV` from the [Tier 3 concept](../../tier-3-advanced.md) for `deploy.target: ecs-aws`. The recipe ships one revision: image, task definition, migrations, service update.

**Infrastructure is the project's Terraform, not this recipe.** The cluster, service, ECR repository, RDS instance, IAM roles, networking and the one-account-per-environment layout belong in the project's own Terraform (or CDK). Two pointers: keep the task definition's non-image fields in Terraform, and have Terraform ignore the service's `task_definition` (`lifecycle { ignore_changes = [task_definition] }`), so `terraform apply` and `just deploy` don't undo each other.

## Per-environment file

`.ffflow/env/<env>.yaml`:

```yaml
region: us-east-1
account_id: "123456789012"
ecr_repo: myapp
cluster: myapp-prod
service: myapp
task_family: myapp                         # task definition family
container: app                             # container name in the task definition
subnets: subnet-aaa,subnet-bbb             # for the migration task (awsvpc)
security_groups: sg-ccc
migrate_command: '["just", "migrate"]'     # JSON array; the image's migration entry point
```

## Recipe

```just
# Push the image to ECR, register a task definition revision, run migrations as a one-off task, update the ECS service
deploy ENV: (_deploy-guard ENV)
    #!/usr/bin/env bash
    set -euo pipefail
    envf=".ffflow/env/$1.yaml"   # $1 passed _deploy-guard's name check
    get() { just _yaml "$envf" "$1"; }
    region=$(get region); acct=$(get account_id); repo=$(get ecr_repo); cluster=$(get cluster)
    service=$(get service); family=$(get task_family); container=$(get container)
    for v in region acct repo cluster service family container; do
        [ -n "${!v}" ] || { echo "deploy: $envf is missing $v" >&2; exit 2; }
    done
    reg="$acct.dkr.ecr.$region.amazonaws.com"
    image="$reg/$repo:$(git rev-parse --short=12 HEAD)"

    aws ecr get-login-password --region "$region" | docker login --username AWS --password-stdin "$reg"
    docker build -t "$image" .
    docker push "$image"

    # New revision = the current task definition with this image swapped in
    td=$(mktemp); trap 'rm -f "$td"' EXIT
    aws ecs describe-task-definition --region "$region" --task-definition "$family" --query taskDefinition \
      | python3 -c 'import json, sys
    t = json.load(sys.stdin)
    for k in ("taskDefinitionArn", "revision", "status", "requiresAttributes", "compatibilities", "registeredAt", "registeredBy", "deregisteredAt"):
        t.pop(k, None)
    for c in t["containerDefinitions"]:
        if c["name"] == sys.argv[1]:
            c["image"] = sys.argv[2]
    json.dump(t, sys.stdout)' "$container" "$image" > "$td"
    rev=$(aws ecs register-task-definition --region "$region" --cli-input-json "file://$td" \
          --query taskDefinition.taskDefinitionArn --output text)

    # Migrations: one-off task on the new revision, before traffic moves
    cmd=$(get migrate_command)
    if [ -n "$cmd" ]; then
        net="awsvpcConfiguration={subnets=[$(get subnets)],securityGroups=[$(get security_groups)],assignPublicIp=DISABLED}"
        task=$(aws ecs run-task --region "$region" --cluster "$cluster" --task-definition "$rev" \
                 --launch-type FARGATE --network-configuration "$net" \
                 --overrides "{\"containerOverrides\":[{\"name\":\"$container\",\"command\":$cmd}]}" \
                 --query 'tasks[0].taskArn' --output text)
        aws ecs wait tasks-stopped --region "$region" --cluster "$cluster" --tasks "$task"
        code=$(aws ecs describe-tasks --region "$region" --cluster "$cluster" --tasks "$task" \
                 --query "tasks[0].containers[?name=='$container'].exitCode | [0]" --output text)
        [ "$code" = 0 ] || { echo "deploy: migration task exited $code; service not updated" >&2; exit 1; }
    fi

    aws ecs update-service --region "$region" --cluster "$cluster" --service "$service" --task-definition "$rev" >/dev/null
    aws ecs wait services-stable --region "$region" --cluster "$cluster" --services "$service"
    echo "deployed $image to $cluster/$service ($rev)"
```

Notes:
- **Credentials** come from the AWS CLI's own configuration (an SSO profile per account locally; in CI, OIDC via `aws-actions/configure-aws-credentials`, see its README). Never put keys in `.ffflow/env/`.
- **Migrations fail closed.** A non-zero migration exit stops the deploy before the service changes. RDS connection details reach the task through the task definition's secrets (Secrets Manager or SSM), owned by Terraform.
- **Rollback** is `update-service` with the previous revision ARN. Schema changes must stay backward-compatible for one revision so that works.
- `aws ecs wait` gives up after its built-in number of attempts; check the AWS CLI docs if your rollouts take longer.

`logs` / `status` hints: `aws logs tail <log-group> --follow` and `aws ecs describe-services --cluster … --services …`.
