# Tier 2 security — TypeScript recipes

Implements the [Tier 2 security](../tier-2-security.md) recipe contract for the TypeScript stack. See that file for the recipe list, rules, CI integration, and anti-patterns. The `vulns` recipe reads the `vulns_threshold` variable defined there (from `.ffflow/stack.yaml`); include that variable line once in the justfile.

```just
# Fail on advisories at or above vulns_threshold. Never modifies files.
vulns:
    pnpm audit --audit-level {{vulns_threshold}}

# Write overrides for patched versions, then reinstall. Review and commit the diff.
vulns-fix:
    pnpm audit --fix
    pnpm install

lic:
    pnpm dlx license-checker --failOn 'GPL-3.0;LGPL-3.0;AGPL-3.0'

sbom:
    pnpm dlx @cyclonedx/cyclonedx-npm --output-file sbom.json

doctor:
    @node --version
    @pnpm --version
    @just --version
    @command -v tsc && tsc --version
    @echo "Environment OK"
```
