# Cartridges

A **port** is something that varies between projects: the tracker, the stack, a deploy target. A **cartridge** is one adapter behind a port: a markdown file a skill reads and follows. fff ships cartridges for each port. A project can add its own, or override a shipped one, in `.ffflow/cartridges/<port>/<name>.md`, without forking the plugin.

This page is a **documented interface** under the [root versioning policy](../../CLAUDE.md#how-we-version). The port names, the lookup rule and the manifest fields below change only in a major release of fff. Adding a port, a manifest field, or a shipped cartridge is additive. A cartridge's prose is not part of the interface; only its manifest and its port's contract are.

## Ports

| Port | Name comes from | Shipped in `plugin/skills/` | Shipped names |
|---|---|---|---|
| `tracker` | `capture:` in `.ffflow/config.yaml` | `plan-capture/cartridges/` | `github-issues`, `jira`, `linear`, `markdown` |
| `audit` | `--type` of `/fff:audit` | `audit/cartridges/` | `architecture`, `char-tests`, `claude-md`, `refactor`, `rid`, `spec`, `tech-debt`, `ui` |
| `stack` | `stack:` in `.ffflow/config.yaml` (each subproject's stack under polyglot) | `stack/cartridges/` | `java`, `polyglot`, `python`, `rust`, `typescript`, `typescript-ui` |
| `justfile` | the tier (`justfile_maturity` in `.ffflow/stack.yaml`, or `/fff:stack-init upgrade <pattern>`), plus `<tier>/<stack>`; `affected` and `test-tiers` when those keys are set | `justfile/cartridges/` | `tier-1-quality`, `tier-2-security`, `tier-3-advanced`, `tier-4-polyglot`, `tier-N-…/<stack>`, `affected`, `test-tiers` |
| `affected` | `affected.adapter` in `.ffflow/config.yaml` (default `git-diff`) | `justfile/cartridges/affected/` | `git-diff`, `nx`, `turborepo` |
| `deploy-target` | `deploy.target` in `.ffflow/stack.yaml` (`none`: no cartridge) | `justfile/cartridges/tier-3-advanced/targets/` | `ecs-aws`, `k8s-gcp`, `vercel` |
| `runtime` | `runtime.kind` in `.ffflow/stack.yaml` (`none`: no cartridge) | `justfile/cartridges/tier-3-advanced/runtime/` | `compose` |

The config value is the name. `capture: youtrack` resolves to `.ffflow/cartridges/tracker/youtrack.md`; `deploy.target: fly` to `.ffflow/cartridges/deploy-target/fly.md`.

**Justfile tiers come in parts.** A tier is a concept file (`tier-2-security`: the recipe list, rules, shared helpers) plus one file per stack (`tier-2-security/python`: that stack's recipe bodies). Each part is its own cartridge, named by its path under the port, so a project can override one stack's bodies, or add a stack fff doesn't ship (`.ffflow/cartridges/justfile/tier-1-quality/go.md`), without copying the concept file. `stack-init` loads the concept and the part for the project's stack, each by the lookup rule.

`affected` and `test-tiers` in the `justfile` port are the shared recipes of those ports (`_affected-base`, `test-tier`); the `affected` port holds the adapters. Ports with no adapters (branch model, test tiers, reviewers) are config only and have no cartridges.

## Lookup rule

Every skill that loads a cartridge states this rule in the same words:

> Look for `.ffflow/cartridges/<port>/<name>.md` in the project first, then the shipped cartridge; if the project's copy is used, print `cartridge <port>/<name>: project-local (.ffflow/cartridges/…)`.

- **Same name overrides.** A project-local `tracker/jira.md` replaces the shipped `jira` entirely; nothing is merged.
- **New names add.** A name fff doesn't ship is valid if the project has it. A name found in neither place is an error, as before: the skill stops and lists what exists.
- **Version range.** If a project-local cartridge's `ffflow:` range excludes the running fff version (`${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`), the skill warns, names the range and the version, and uses the cartridge anyway.
- **Audit default run.** `/fff:audit` with no `--type` runs every shipped cartridge that applies, plus every project-local audit cartridge, unless its `## Purpose` says it doesn't apply at this level.

## Manifest

Every cartridge, shipped or local, starts with YAML frontmatter:

```yaml
---
name: youtrack                 # required. Its path under the port, without .md
port: tracker                  # required. One of the ports above
ffflow: ">=0.5.0"              # required. fff versions it's written for
reads: [tracker.transport, tracker.status_map]   # optional. Config keys it reads
provides: [create-epic, create-task, link, view, list-children, comment, transition, close]  # see below
---
```

| Field | Why it exists |
|---|---|
| `name` | Must equal the file's path under its port, so a copied file can't silently answer to the wrong name. `/fff:cartridges list` prints it. |
| `port` | Must equal the directory it sits in; the contract checker picks the port's contract from it. |
| `ffflow` | Skills compare it with the running version and warn when it's excluded. Space-separated comparators, all of which must hold: `>=0.5.0`, `>=0.5.0 <1.0.0`. Operators `>=`, `>`, `<=`, `<`, `=`. |
| `reads` | Dotted keys from `.ffflow/config.yaml` or `.ffflow/stack.yaml`. Tells the reader of an override which config drives it; the checker fails a key the body never mentions. |
| `provides` | Recipe ports (`justfile`, `affected`, `deploy-target`, `runtime`): required, the recipes it defines. `stack-assess` checks the project's justfile against it. Tracker: the verbs it supports; a verb left out must say `Unsupported:`. Audit: optional, its mechanical-check recipe. |

Lists may be flow (`[a, b]`) or block (`- a`). No other fields: a shipped cartridge with one fails the tests; a local one gets a warning.

Port-specific declarations stay in the body, where the reading skill already looks:

- **Stack:** the `## Dimensions` YAML block carries `stack:` (equal to the name), optional `extends:` (a base stack, loaded first) and optional `max_level:` (`L0`–`L3`; absent means L3), read by `init-ffflow` and `adopt-ffflow`.
- **Tracker:** `## Capabilities` and `## Verbs`, per the [tracker protocol](../skills/plan-capture/SKILL.md#tracker-protocol-verbs).
- **Audit:** `## Mechanical check`, per the `audit` skill.

## Port contracts

What the checker enforces beyond the manifest:

| Port | Contract |
|---|---|
| `tracker` | The tracker protocol: every verb under `## Verbs`, every key under `## Capabilities`, `issue_ref` a valid regex (`check_cartridge` in `plugin/tests/test_tracker_conformance.py`). `provides`, when given, matches the verbs not marked `Unsupported:`. |
| `audit` | `name` is the `--type` value: lowercase and hyphens, no `/`. Has a `## Purpose` saying what it audits and when it applies. |
| `stack` | A `## Dimensions` YAML block with `stack: <name>`; `max_level` is a level; `extends` names a known stack. |
| `justfile` | `provides` is non-empty, and each recipe in it is a recipe heading in a ```` ```just ```` block. |
| `affected` | As `justfile`, and provides `affected`. |
| `deploy-target` | As `justfile`, and provides `deploy`. |
| `runtime` | As `justfile`, and provides `dev-up` and `dev-down`. |

## Checking local cartridges

From a session, `/fff:cartridges check`. From a shell, with the plugin's path:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tests/test_cartridge_contracts.py" --check .ffflow/cartridges
```

In this repo, `python3 plugin/tests/test_cartridge_contracts.py --check <path-to-.ffflow/cartridges>`. Stdlib only. It prints `ok` or `FAIL` per file with each problem, warns on an excluded `ffflow:` range or an unknown field, and exits `1` if any file fails. Projects can run it in CI. `--list <project-root>` prints every port's shipped and project-local cartridges and marks overrides.

## Writing a local cartridge

1. Pick the port and the name. Overriding: copy the shipped file (`/fff:cartridges list` shows where it is) and keep its name. Adding: choose a new name and set the config value to it.
2. Write the manifest. Set `ffflow:` to the fff versions you tested with.
3. Meet the port's contract. Start from a shipped cartridge of the same port: same sections, same recipe names.
4. Run the check. Commit the file; it's project source.
5. Use it. The skill prints `cartridge <port>/<name>: project-local (…)` when it loads it.

An override doesn't follow later fixes to the shipped cartridge. When fff releases, `/fff:cartridges list` shows which shipped cartridges you've overridden; compare them with the new shipped copy.
