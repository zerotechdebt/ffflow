---
name: cartridges
description: List the cartridges behind each FFFlow port (tracker, audit, stack, justfile, affected, deploy-target, runtime), shipped and project-local, marking overrides; or check the project's own cartridges in .ffflow/cartridges/ against their port contracts.
---

# cartridges

## Purpose

Show which adapter each port can load in this project, and check the ones the project wrote. The interface (ports, lookup rule, manifest, contracts) is in [`docs/cartridges.md`](../../docs/cartridges.md). Read-only.

## Usage

```
/fff:cartridges list     # every port: shipped and project-local cartridges, overrides marked
/fff:cartridges check    # run the contract checks on .ffflow/cartridges/
```

No argument means `list`.

## list

Run from the project root:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tests/test_cartridge_contracts.py" --list .
```

Print its output. Then add one line per port whose config selects a cartridge, naming the one in use and where it comes from, by the lookup rule: `tracker: youtrack (project-local, from capture:)`. Config keys per port are in the doc's Ports table. A selected name found nowhere: say so; the loading skill will stop on it.

If any project-local cartridge overrides a shipped one, end with: overrides don't follow fixes to the shipped copy; compare them after upgrading fff.

## check

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tests/test_cartridge_contracts.py" --check .ffflow/cartridges
```

Print its output. Exit `1` means at least one cartridge fails its contract: list each problem with the file, and point at a shipped cartridge of the same port as the model to follow. Warnings (an `ffflow:` range that excludes this version, an unknown manifest field) don't fail. No `.ffflow/cartridges/`: say the project has no local cartridges.

## Anti-patterns

- Editing a cartridge from here. This skill reports; the project owns its cartridges.
- Copying a shipped cartridge into the project "just in case". An override you don't need stops receiving fixes.
