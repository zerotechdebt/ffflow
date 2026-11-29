---
name: tier-2-security/python
port: justfile
ffflow: ">=0.5.0"
provides: [vulns, vulns-fix, licenses, sbom, doctor]
---
# Tier 2 security — Python recipes

Implements the [Tier 2 security](../tier-2-security.md) recipe contract for the Python stack. See that file for the recipe list, the shared recipes these call (`vulns_threshold`, `_suppressions`, `_evidence-dir`, `_license-deny`, `secrets`), suppressions, evidence, CI integration and anti-patterns.

Tools (dev dependencies): `pip-audit`, `pip-licenses`, `cyclonedx-bom` (provides `cyclonedx-py`).

```just
# Fail on any known vulnerability not suppressed (pip-audit has no severity filter, so vulns_threshold doesn't apply). Never modifies files.
vulns:
    #!/usr/bin/env bash
    set -euo pipefail
    ev=$(just _evidence-dir)
    ignores=$(just _suppressions vulns | sed 's/^/--ignore-vuln /' | tr '\n' ' ')
    uv run pip-audit $ignores 2>&1 | tee ${ev:+"$ev/vulns.txt"}

# Upgrade locked dependencies within their constraints, then re-scan. Review and commit uv.lock.
vulns-fix:
    uv lock --upgrade
    uv sync
    uv run pip-audit

# Fail on installed packages whose licence matches compliance.licenses.deny (default GPL;LGPL;AGPL; substring match). Never modifies files.
licenses:
    #!/usr/bin/env bash
    set -euo pipefail
    ev=$(just _evidence-dir)
    deny=$(just _license-deny); deny=${deny:-GPL;LGPL;AGPL}
    skip=$(just _suppressions licenses | tr '\n' ' ')
    uv run pip-licenses --from=mixed --partial-match --fail-on="$deny" ${skip:+--ignore-packages $skip} 2>&1 \
      | tee ${ev:+"$ev/licenses.txt"}

# Write a CycloneDX SBOM of the project environment (evidence folder, else ./sbom.json)
sbom:
    #!/usr/bin/env bash
    set -euo pipefail
    ev=$(just _evidence-dir)
    uv run cyclonedx-py environment --output-format JSON --output-file "${ev:-.}/sbom.json"

doctor:
    @python --version
    @uv --version
    @just --version
    @command -v ruff && ruff --version
    @command -v mypy && mypy --version
    @if command -v gitleaks >/dev/null; then gitleaks version; elif just --summary | tr ' ' '\n' | grep -qx secrets; then echo "gitleaks: missing, and just secrets needs it" >&2; exit 1; else echo "(gitleaks not installed; only just secrets needs it)"; fi
    @echo "Environment OK"
```

Notes:
- Python licence strings are free text from package metadata (`GPLv3`, `GNU General Public License v3 (GPLv3)`), not SPDX ids. `--partial-match` matches deny entries as substrings, so write them as the strings `uv run pip-licenses --from=mixed` prints. `GPL` also matches `LGPL`; that's the old default's intent.
- `pip-licenses` sees the whole environment, dev tools included. To check runtime dependencies only, run it in an environment synced without dev groups (`uv sync --no-dev`).
- Suppressed vulnerability ids go to pip-audit as `--ignore-vuln`; suppressed licence ids are package names, passed as `--ignore-packages`.
