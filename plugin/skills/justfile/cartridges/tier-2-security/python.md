# Tier 2 security — Python recipes

Implements the [Tier 2 security](../tier-2-security.md) recipe contract for the Python stack. See that file for the recipe list, rules, CI integration, and anti-patterns. The `vulns` recipe reads the `vulns_threshold` variable defined there (from `.ffflow/stack.yaml`); include that variable line once in the justfile.

```just
# Fail on any known vulnerability not ignored. pip-audit can't filter by severity,
# so vulns_threshold doesn't apply here; ignore single findings with
# `--ignore-vuln <ID>` (each with a tracking issue and expiry). Never modifies files.
vulns:
    uv run pip-audit

# Upgrade locked dependencies within their constraints, then re-scan. Review and commit uv.lock.
vulns-fix:
    uv lock --upgrade
    uv sync
    uv run pip-audit

lic:
    uv run pip-licenses --format=markdown --fail-on='GPL;LGPL;AGPL'

sbom:
    uv run cyclonedx-py -o sbom.json

doctor:
    @python --version
    @uv --version
    @just --version
    @command -v ruff && ruff --version
    @command -v mypy && mypy --version
    @echo "Environment OK"
```
