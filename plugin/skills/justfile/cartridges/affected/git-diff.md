---
name: git-diff
port: affected
ffflow: ">=0.5.0"
provides: [affected]
---
# Affected adapter — git-diff (default)

Implements the [affected](../affected.md) contract with plain git. Works on every stack, single-package or not.

```just
# Print paths changed since the merge base with the PR base (committed, uncommitted and untracked), one per line
affected:
    #!/usr/bin/env bash
    set -euo pipefail
    base=$(just _affected-base)
    { git -c core.quotePath=false diff --name-only "$base"; git -c core.quotePath=false ls-files --others --exclude-standard; } | sort -u
```

`git diff --name-only <commit>` compares that commit with the working tree, so uncommitted edits count; `ls-files --others` adds new files not yet staged. That suits the dev loop, where `test-smart` runs before the commit.

`test-smart` bodies for this adapter live in the per-language `tier-3-advanced/` files: they turn the paths into a test selection.
