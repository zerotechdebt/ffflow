---
name: tier-2-security/rust
port: justfile
ffflow: ">=0.5.0"
provides: [vulns, vulns-fix, licenses, sbom, doctor]
---
# Tier 2 security — Rust recipes

Implements the [Tier 2 security](../tier-2-security.md) recipe contract for the Rust stack. See that file for the recipe list, the shared recipes these call (`vulns_threshold`, `_unrecorded`, `_evidence-dir`, `secrets`), suppressions, evidence, CI integration and anti-patterns.

`cargo-deny` covers vulnerabilities, licences, and dependency policy in one tool. Config lives in `deny.toml` at the workspace root (the `stack` skill's `rust.md` cartridge supplies the template).

```just
# Fail on RustSec advisories not ignored in deny.toml, or ignored with no suppression entry (no severity floor). Never modifies files.
vulns:
    #!/usr/bin/env bash
    set -euo pipefail
    just _unrecorded vulns 'RUSTSEC-[0-9]{4}-[0-9]{4}' deny.toml
    ev=$(just _evidence-dir)
    cargo deny check advisories 2>&1 | tee ${ev:+"$ev/vulns.txt"}

# Update Cargo.lock to the newest compatible versions, then re-scan. Review and commit Cargo.lock.
vulns-fix:
    cargo update
    cargo deny check advisories

# Fail on crate licences outside deny.toml's allow-list (keep it free of compliance.licenses.deny). Never modifies files.
licenses:
    #!/usr/bin/env bash
    set -euo pipefail
    just _suppressions licenses >/dev/null   # fails on an expired licence suppression
    ev=$(just _evidence-dir)
    cargo deny check licenses 2>&1 | tee ${ev:+"$ev/licenses.txt"}

# Write a CycloneDX SBOM per crate (bom.json beside each Cargo.toml; copied to the evidence folder when set)
sbom:
    #!/usr/bin/env bash
    set -euo pipefail
    ev=$(just _evidence-dir)
    cargo cyclonedx --format json --output-pattern bom
    [ -z "$ev" ] || find . -path ./target -prune -o -name bom.json -print | tar cf - -T - | tar xf - -C "$ev"

doctor:
    @rustc --version
    @cargo --version
    @cargo nextest --version 2>/dev/null || echo "(cargo-nextest not installed)"
    @cargo llvm-cov --version 2>/dev/null || echo "(cargo-llvm-cov not installed)"
    @if command -v gitleaks >/dev/null; then gitleaks version; elif just --summary | tr ' ' '\n' | grep -qx secrets; then echo "gitleaks: missing, and just secrets needs it" >&2; exit 1; else echo "(gitleaks not installed; only just secrets needs it)"; fi
    @just --version
    @echo "Environment OK"
```

Install: `cargo install --locked cargo-deny cargo-cyclonedx`.

Notes:
- **Licences are an allow-list** in `deny.toml` (`[licenses] allow = [...]`). `compliance.licenses.deny` is the policy statement; keep every denied licence out of `allow`.
- **Suppressions:** cargo-deny ignores advisories listed in `deny.toml`'s `[advisories] ignore`. Put each RUSTSEC id there and in the suppressions file; `_unrecorded` fails on one that's only in `deny.toml`.
- **SBOM flags** changed across cargo-cyclonedx releases; check `cargo cyclonedx --help` for the output-naming flag in your version.
