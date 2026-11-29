---
name: tier-2-security/java
port: justfile
ffflow: ">=0.5.0"
provides: [vulns, vulns-fix, licenses, sbom, doctor]
---
# Tier 2 security — Java recipes

Implements the [Tier 2 security](../tier-2-security.md) recipe contract for the Java stack. See that file for the recipe list, the shared recipes these call (`vulns_threshold`, `_unrecorded`, `_evidence-dir`, `secrets`), suppressions, evidence, CI integration and anti-patterns.

```just
# Fail on CVEs at or above vulns_threshold (as a CVSS floor), and on OWASP suppressions with no entry. Never modifies files.
vulns:
    #!/usr/bin/env bash
    set -euo pipefail
    just _vulns-threshold-check
    case "{{vulns_threshold}}" in
      low) cvss=0 ;; moderate) cvss=4 ;; high) cvss=7 ;; critical) cvss=9 ;;
    esac
    sup=dependency-check-suppressions.xml
    just _unrecorded vulns 'CVE-[0-9]{4}-[0-9]+' "$sup"
    ev=$(just _evidence-dir)
    mvn -q org.owasp:dependency-check-maven:check -DfailBuildOnCVSS=$cvss \
      $([ -f "$sup" ] && echo "-DsuppressionFile=$sup") 2>&1 | tee ${ev:+"$ev/vulns.txt"}

# Maven has no safe automatic fix: list available dependency updates to apply by hand.
vulns-fix:
    mvn -q versions:display-dependency-updates

# Fail on third-party licences excluded in the license-maven-plugin config (keep it in step with compliance.licenses.deny). Never modifies files.
licenses:
    #!/usr/bin/env bash
    set -euo pipefail
    just _suppressions licenses >/dev/null   # fails on an expired licence suppression
    ev=$(just _evidence-dir)
    mvn -q org.codehaus.mojo:license-maven-plugin:add-third-party -Dlicense.failOnBlacklist=true 2>&1 \
      | tee ${ev:+"$ev/licenses.txt"}

# Write an aggregate CycloneDX SBOM (target/bom.json; copied to the evidence folder when set)
sbom:
    #!/usr/bin/env bash
    set -euo pipefail
    ev=$(just _evidence-dir)
    mvn -q org.cyclonedx:cyclonedx-maven-plugin:makeAggregateBom
    [ -z "$ev" ] || cp target/bom.json "$ev/sbom.json"

doctor:
    @java -version
    @mvn --version
    @just --version
    @if command -v gitleaks >/dev/null; then gitleaks version; elif just --summary | tr ' ' '\n' | grep -qx secrets; then echo "gitleaks: missing, and just secrets needs it" >&2; exit 1; else echo "(gitleaks not installed; only just secrets needs it)"; fi
    @echo "Environment OK"
```

Notes:
- **Licence policy lives in the pom.** The codehaus `license-maven-plugin` fails `add-third-party` (with `failOnBlacklist`) on any licence in its `excludedLicenses` parameter. Set that list in the plugin's `<configuration>` to match `compliance.licenses.deny`; check the plugin's docs for the format. (Pre-0.5.0 this recipe ran `license:check`, which on most setups checks source-file headers, not dependency licences.)
- **Suppressions:** OWASP dependency-check reads a suppression XML (`-DsuppressionFile`); its entries can carry their own `until` date. Put each CVE there and in the suppressions file; `_unrecorded` fails on one that's only in the XML.
- **SBOM path:** check the cyclonedx-maven-plugin docs if your configuration changes `outputName` or `outputFormat`.
