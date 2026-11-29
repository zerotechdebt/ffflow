# Tier 2 security — Rust recipes

Implements the [Tier 2 security](../tier-2-security.md) recipe contract for the Rust stack. See that file for the recipe list, rules, CI integration, and anti-patterns. The `vulns` recipe reads the `vulns_threshold` variable defined there (from `.ffflow/stack.yaml`); include that variable line once in the justfile.

`cargo-deny` covers vulnerabilities, licenses, and dependency policy in one tool. Config lives in `deny.toml` at the workspace root (the `stack` skill's `rust.md` cartridge supplies the template).

```just
# Fail on any RustSec advisory not ignored in deny.toml. cargo-deny has no severity
# floor, so vulns_threshold doesn't apply here. Never modifies files.
vulns:
    cargo deny check advisories

# Update Cargo.lock to the newest compatible versions, then re-scan. Review and commit Cargo.lock.
vulns-fix:
    cargo update
    cargo deny check advisories

lic:
    cargo deny check licenses

sbom:
    cargo cyclonedx --format json --output-pattern bom

doctor:
    @rustc --version
    @cargo --version
    @cargo nextest --version 2>/dev/null || echo "(cargo-nextest not installed)"
    @cargo llvm-cov --version 2>/dev/null || echo "(cargo-llvm-cov not installed)"
    @just --version
    @echo "Environment OK"
```

Install: `cargo install --locked cargo-deny cargo-cyclonedx`.
