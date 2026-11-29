# Tier 2 security — Java recipes

Implements the [Tier 2 security](../tier-2-security.md) recipe contract for the Java stack. See that file for the recipe list, rules, CI integration, and anti-patterns. The `vulns` recipe reads the `vulns_threshold` variable defined there (from `.ffflow/stack.yaml`); include that variable line once in the justfile.

```just
# Fail on CVEs at or above vulns_threshold (as a CVSS floor). Never modifies files.
vulns:
    #!/usr/bin/env bash
    set -euo pipefail
    case "{{vulns_threshold}}" in
      low) cvss=0 ;; moderate) cvss=4 ;; high) cvss=7 ;; critical) cvss=9 ;;
      *) echo "vulns: unknown vulns_threshold '{{vulns_threshold}}'" >&2; exit 2 ;;
    esac
    mvn -q org.owasp:dependency-check-maven:check -DfailBuildOnCVSS=$cvss

# Maven has no safe automatic fix: list available dependency updates to apply by hand.
vulns-fix:
    mvn -q versions:display-dependency-updates

lic:
    mvn -q license:check

sbom:
    mvn -q org.cyclonedx:cyclonedx-maven-plugin:makeAggregateBom

doctor:
    @java -version
    @mvn --version
    @just --version
    @echo "Environment OK"
```
