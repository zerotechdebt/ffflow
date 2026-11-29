---
name: tier-3-advanced/java
port: justfile
ffflow: ">=0.5.0"
provides: [test-smart, migrate]
---
# Tier 3 production — Java hints

Implements the [Tier 3 production](../tier-3-advanced.md) recipe contract for the Java stack. These are starting hints — Tier 3 recipes are highly project-specific. See the concept file for rules, deploy targets, promotion and per-environment configuration.

```just
# Run the test classes for Java files changed since the PR base (Foo.java → FooTest; dev loop, not CI)
test-smart:
    #!/usr/bin/env bash
    set -euo pipefail
    changed=$(just affected)
    tests=$(grep '\.java$' <<<"$changed" | xargs -r -n1 basename | sed 's/\.java$//; s/Test$//; s/$/Test/' | sort -u | paste -sd, - || true)
    if [ -z "$tests" ]; then echo "test-smart: no Java changes since the PR base"; exit 0; fi
    mvn -q test -Dtest="$tests" -Dsurefire.failIfNoSpecifiedTests=false

# Run database migrations forward
migrate:
    mvn -q liquibase:update
```

Name-mapping misses tests that exercise a class from elsewhere; it's a fast first pass, and CI runs the full tier.

`deploy`: see the concept file's target table. The Dockerfile runs `mvn package`.
