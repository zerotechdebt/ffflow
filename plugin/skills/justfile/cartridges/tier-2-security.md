---
name: tier-2-security
port: justfile
ffflow: ">=0.5.0"
provides: [vulns, vulns-fix, licenses, sbom, secrets, doctor]
---
# Justfile cartridge: Tier 2 — security and compliance

## Purpose

Add Tier 2 justfile recipes — vulnerability, licence and secret scanning, an SBOM, and per-commit evidence of what each scan found. Adopted when a project is deploying to production, handling sensitive data, or under regulatory requirements.

## Recipes

```just
# Vulnerability scan: fail on findings at or above vulns_threshold. Never modifies files.
vulns:
    <stack-specific scanner, check-only, at {{vulns_threshold}}>

# Apply available vulnerability fixes (rewrites manifests / lockfile). Run by people, never by CI.
vulns-fix:
    <stack-specific fixer>

# Licence check: fail on dependency licences in compliance.licenses.deny. Never modifies files.
licenses:
    <stack-specific licence checker>

# Old name for `licenses`; kept so existing hooks and CI keep working
alias lic := licenses

# Write a CycloneDX SBOM (to the evidence folder when compliance.evidence_dir is set). Check-only for the source tree.
sbom:
    <stack-specific SBOM generator>

# Secret scan of the git history with gitleaks. Never modifies files.
secrets:
    <shared recipe below>

# Environment health check (tools, versions, configuration)
doctor:
    <validate dev environment>
```

Every scanner is check-only: it reads the tree and exits non-zero on findings. The only recipe that writes project files is `vulns-fix`, run by a person. `sbom` and the evidence folder are generated output, not source.

## Config

`.ffflow/stack.yaml`, next to `justfile_maturity`. Every key is optional.

```yaml
justfile_maturity: 2
compliance:
  vulns_threshold: critical                 # low | moderate | high | critical; absent means critical
  licenses:
    deny: [GPL-3.0, AGPL-3.0]               # absent → the stack file's default deny list
  suppressions: .ffflow/suppressions.yaml   # the default path
  evidence_dir: compliance/evidence         # absent → no evidence written
```

0.4.4's top-level `vulns_threshold:` still works. When both are set, `compliance.vulns_threshold` wins. Either must be one of `low`, `moderate`, `high`, `critical`; anything else makes `vulns` fail with a message. Write mappings in block style, as above: `_yaml` refuses flow maps (`licenses: { deny: … }`).

## Shared recipes

Include these once per justfile, with `set positional-arguments` and `_yaml` from the `justfile` skill's Ports section. The per-language files call them.

```just
# Severity floor for `vulns`: compliance.vulns_threshold, else top-level vulns_threshold (0.4.4), else critical; `invalid` unless low|moderate|high|critical
vulns_threshold := `f=.ffflow/stack.yaml; [ -f $f ] || f=/dev/null; awk '/^compliance:/{c=1;next} /^[^[:space:]#]/{c=0} c&&/^[[:space:]]+vulns_threshold:/{v=$2} /^vulns_threshold:/{t=$2} END{s=(v!=""?v:(t!=""?t:"critical")); gsub(/["\047]/,"",s); print (s ~ /^(low|moderate|high|critical)$/ ? s : "invalid")}' $f`

# Fail unless vulns_threshold is one of the four severities (a recipe, so a bad value breaks only `vulns`)
_vulns-threshold-check:
    @[ "{{vulns_threshold}}" != invalid ] || { echo "vulns: vulns_threshold in .ffflow/stack.yaml must be low, moderate, high or critical" >&2; exit 2; }

# Print active suppression ids for SCANNER, one per line; fail on an expired entry or one missing reason/expires
_suppressions SCANNER:
    #!/usr/bin/env bash
    set -euo pipefail
    f=$(just _yaml .ffflow/stack.yaml compliance.suppressions); f=${f:-.ffflow/suppressions.yaml}
    [ -f "$f" ] || exit 0
    awk -v want="$1" -v today="$(date -u +%F)" -v file="$f" '
      function val(s) { sub(/^[^:]*:[[:space:]]*/, "", s); sub(/[[:space:]]+#.*$/, "", s); sub(/[[:space:]]+$/, "", s); gsub(/^["\047]|["\047]$/, "", s); return s }
      function flush() {
        if (seen && id == "") { printf "%s: a suppression entry has no id\n", file > "/dev/stderr"; bad = 1 }
        else if (seen && (sc == "" || sc == want)) {
          if (why == "" || until == "") { printf "%s: suppression %s needs reason and expires\n", file, id > "/dev/stderr"; bad = 1 }
          else if (until < today) { printf "%s: suppression %s expired %s (%s)\n", file, id, until, why > "/dev/stderr"; bad = 1 }
          else print id
        }
        seen = 0; id = why = until = sc = ""
      }
      /^[[:space:]]*(#|$)/ { next }
      /^[[:space:]]*-[[:space:]]/ { flush(); seen = 1; sub(/-[[:space:]]+/, "") }   # a new entry; its first key is on this line
      /^[[:space:]]*id:/      { id = val($0); next }
      /^[[:space:]]*reason:/  { why = val($0); next }
      /^[[:space:]]*expires:/ { until = val($0); next }
      /^[[:space:]]*scanner:/ { sc = val($0); next }
      END { flush(); exit bad }' "$f"

# Fail when a scanner's own ignore file (FILES) ignores an id matching REGEX that has no active suppression
_unrecorded SCANNER REGEX +FILES:
    #!/usr/bin/env bash
    set -euo pipefail
    scanner=$1 regex=$2; shift 2
    active=$(just _suppressions "$scanner")
    bad=0
    for f in "$@"; do
        [ -f "$f" ] || continue
        for id in $(grep -oE -- "$regex" "$f" | sort -u); do
            grep -qxF -- "$id" <<<"$active" || { echo "$scanner: $f ignores $id with no entry in the suppressions file" >&2; bad=1; }
        done
    done
    exit $bad

# Print (and create) this release's or commit's evidence folder under compliance.evidence_dir; nothing when unset
_evidence-dir:
    #!/usr/bin/env bash
    set -euo pipefail
    root=$(just _yaml .ffflow/stack.yaml compliance.evidence_dir)
    [ -n "$root" ] || exit 0
    key=${EVIDENCE_KEY:-$(git describe --tags --exact-match 2>/dev/null || git rev-parse --short=12 HEAD)}
    mkdir -p "$root/$key"
    echo "compliance: evidence in $root/$key (from .ffflow/stack.yaml)" >&2
    echo "$root/$key"

# Print compliance.licenses.deny as a ;-separated list; nothing when unset
_license-deny:
    #!/usr/bin/env bash
    set -euo pipefail
    just _yaml .ffflow/stack.yaml compliance.licenses.deny list | paste -sd';' -

# Scan the git history for committed secrets with gitleaks (fingerprints in the suppressions file are skipped). Never modifies files.
secrets:
    #!/usr/bin/env bash
    set -euo pipefail
    ev=$(just _evidence-dir)
    ign=$(mktemp); trap 'rm -f "$ign"' EXIT
    just _suppressions secrets > "$ign"
    gitleaks git . --no-banner --redact --gitleaks-ignore-path "$ign" \
      ${ev:+--report-format json --report-path "$ev/secrets.json"}
```

`secrets` is the same on every stack. `gitleaks git` reads the history with `git log -p`, so CI checks out with `fetch-depth: 0`. `--redact` keeps secret values out of logs and the report. Install gitleaks from its release binaries or package manager (see its README).

## Per-language implementations

The `vulns`, `vulns-fix`, `licenses`, `sbom` and `doctor` bodies live in one file per stack under `tier-2-security/`. Load only the file for the stack you're activating — the concept (this file) stays language-agnostic.

| Stack | Detail file |
|---|---|
| Python | [`tier-2-security/python.md`](tier-2-security/python.md) |
| TypeScript | [`tier-2-security/typescript.md`](tier-2-security/typescript.md) |
| Java | [`tier-2-security/java.md`](tier-2-security/java.md) |
| Rust | [`tier-2-security/rust.md`](tier-2-security/rust.md) |

Adding a stack = add one file in `tier-2-security/`; do not edit this concept file.

## Severity threshold

`vulns` fails on findings at or above `vulns_threshold`. Absent means `critical`, the old default. The justfile reads the key into the `vulns_threshold` variable above, so the policy lives in one place and the recipe comment can say what it really does. Scanners that can't filter by severity (pip-audit, cargo-deny) fail on any finding not suppressed; their per-language files say so.

## Suppressions

One file records every finding a scanner is told to skip, with a reason and an expiry:

```yaml
# .ffflow/suppressions.yaml
- id: GHSA-abcd-efgh-ijkl
  scanner: vulns            # vulns | licenses | secrets; absent → applies to every scanner
  reason: "Parser path unreachable from our code. Upgrade tracked in #412."
  expires: 2027-01-31       # YYYY-MM-DD
- id: 3f2a9c1:tests/fixtures/fake.pem:private-key:1
  scanner: secrets          # gitleaks fingerprint (from its report)
  reason: "Test fixture key, never deployed."
  expires: 2027-06-30
```

- **Expired fails.** A scanner fails while any of its entries is past `expires`, or lacks a `reason` or `expires`. Renew with a new reason, or fix the finding and delete the entry.
- **Ids are the scanner's own:** an advisory id (GHSA, CVE, PYSEC, RUSTSEC) for `vulns`, a package name for `licenses`, a gitleaks fingerprint for `secrets`.
- **One record.** Where a scanner can only ignore through its own config file (pnpm's `audit.ignore`, cargo-deny's `deny.toml`, an OWASP suppression XML), the id goes in both, and the recipe runs `_unrecorded`, which fails on any id the tool ignores without an entry here. Removing the entry here then fails the scan until the tool's ignore goes too.

## Evidence

With `compliance.evidence_dir` set, each scanner writes its report to `<evidence_dir>/<key>/`, where `<key>` is `EVIDENCE_KEY` if set, else the exact tag on `HEAD` (a release), else the short commit SHA:

```
compliance/evidence/v1.4.0/
  vulns.txt   licenses.txt   secrets.json   sbom.json
```

That's the scanners' own output for that commit, kept together: what was scanned, with which tool, and what it found. `ci-gates`' merge and promotion workflow runs the scanners with evidence on and uploads the folder as a build artifact. It's raw material for an audit trail; on its own it doesn't satisfy SOC 2 or any other framework, which also ask about process, access and review. Locally the folder is generated output: add `compliance/evidence/` to `.gitignore` unless the team decides to commit release evidence.

## Rules

- **Every scanner is check-only.** It reports and exits non-zero; it never rewrites a manifest or lockfile. A gate that "fixes" in CI passes a tree nobody committed, and locally it leaves surprise changes behind.
- **Fixing is `vulns-fix`**, run by a person, reviewed, and committed like any other dependency change. Never in CI or hooks.
- **`vulns`, `licenses` and `secrets` run on every PR in CI** (they gate the merge).
- **`sbom` runs on merge and promotion builds** (an artifact), not every PR.
- **`doctor` is local-only** (helps new developers).
- **None of these go in `check-all` by default** — they're CI gates, not dev-loop fast checks.

## CI integration

`ci-gates` adds a `gate-security` job at `justfile_maturity` ≥ 2 on PRs, and an evidence-producing `compliance` job on merge and promotion. See the `ci-gates` skill for both.

This is a separate track from the four-gate spec model. Failures block.

## Anti-patterns

- Suppressing a finding in the tool's own config with no entry in the suppressions file. `_unrecorded` fails on it.
- A suppression with no expiry, or renewing one without a new reason.
- A `vulns` recipe with `--fix`. Scanning and fixing are separate recipes.
- Raising `vulns_threshold` to make a finding go away. Fix it, or suppress that one finding with a tracked expiry.
- Permitting all licences ("we'll deal with it later"). Pick the policy and enforce it.
- Running `sbom` on every commit. It's slow and the artifact is only needed at merge and release.
- Calling the evidence folder a compliance certificate. It's what the scanners said, nothing more.
- Skipping `doctor` for new developers. Ten minutes of "doctor failed → fix" saves an hour of "tests fail mysteriously."

## Friction addressed

- Vulnerabilities and leaked secrets discovered at audit time, not at introduction.
- Licence surprises in legal review.
- "Why is this CVE ignored, and since when?" — one file, with reasons and expiry dates.
- Rebuilding "what did the scanners say about v1.4.0?" by hand.
- Dev environment drift causing "works on my machine" issues.
