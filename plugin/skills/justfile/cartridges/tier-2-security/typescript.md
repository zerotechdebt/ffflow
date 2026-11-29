---
name: tier-2-security/typescript
port: justfile
ffflow: ">=0.5.0"
provides: [vulns, vulns-fix, licenses, sbom, doctor]
---
# Tier 2 security — TypeScript recipes

Implements the [Tier 2 security](../tier-2-security.md) recipe contract for the TypeScript stack. See that file for the recipe list, the shared recipes these call (`vulns_threshold`, `_suppressions`, `_unrecorded`, `_evidence-dir`, `_license-deny`, `secrets`), suppressions, evidence, CI integration and anti-patterns.

```just
# Fail on advisories at or above vulns_threshold, and on pnpm audit ignores with no suppression entry. Never modifies files.
vulns:
    #!/usr/bin/env bash
    set -euo pipefail
    just _unrecorded vulns 'GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}' pnpm-workspace.yaml package.json
    ev=$(just _evidence-dir)
    pnpm audit --audit-level {{vulns_threshold}} 2>&1 | tee ${ev:+"$ev/vulns.txt"}

# Write overrides for patched versions, then reinstall. Review and commit the diff.
vulns-fix:
    pnpm audit --fix
    pnpm install

# Fail on dependency licences in compliance.licenses.deny (default GPL-3.0;LGPL-3.0;AGPL-3.0). Never modifies files.
licenses:
    #!/usr/bin/env bash
    set -euo pipefail
    ev=$(just _evidence-dir)
    deny=$(just _license-deny); deny=${deny:-GPL-3.0;LGPL-3.0;AGPL-3.0}
    skip=$(just _suppressions licenses | paste -sd';' -)
    pnpm dlx license-checker --failOn "$deny" ${skip:+--excludePackages "$skip"} 2>&1 | tee ${ev:+"$ev/licenses.txt"}

# Write a CycloneDX SBOM from the lockfile with syft (evidence folder, else ./sbom.json)
sbom:
    #!/usr/bin/env bash
    set -euo pipefail
    ev=$(just _evidence-dir)
    syft . -o cyclonedx-json="${ev:-.}/sbom.json"

doctor:
    @node --version
    @pnpm --version
    @just --version
    @command -v tsc && tsc --version
    @command -v gitleaks && gitleaks version
    @command -v syft && syft version
    @echo "Environment OK"
```

Notes:
- **Ignoring an advisory:** pnpm reads ignores from `audit.ignore` in `pnpm-workspace.yaml` (the older `auditConfig.ignoreGhsas` still works). `pnpm audit --ignore <GHSA>` writes it there. Add the same GHSA id to the suppressions file with a reason and expiry; `_unrecorded` fails the scan on an ignore with no entry.
- **Licence suppressions** are `name@version` entries, passed as `--excludePackages`.
- **SBOM with syft**, because `@cyclonedx/cyclonedx-npm` reads npm's dependency tree and doesn't cover pnpm. syft reads `pnpm-lock.yaml`. Install it from its release binaries (see its README); in CI, `anchore/sbom-action/download-syft` installs it (check that action's README for the current major).
