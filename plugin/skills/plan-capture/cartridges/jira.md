---
name: jira
port: tracker
ffflow: ">=0.5.0"
provides: [create-epic, create-task, link, view, list-children, comment, transition, close]
---
# Capture cartridge: Jira

## Purpose

Jira backend for the tracker protocol defined in `plan-capture`. Capture creates one Epic + N Story/Task issues; the work skills read, transition and close them.

## When to invoke

Loaded by `plan-capture`, `work-issue`, `work-epic` and `work-fanout` when `.ffflow/config.yaml` has `capture: jira`.

## Prerequisites

One transport, picked by `tracker.transport` (default `cli`):

- **`cli`** — the Jira CLI (`jira me` succeeds). Command lines below assume ankitpokhrel/jira-cli; flags differ between versions, so check `jira <command> --help` when one fails.
- **`rest`** — `JIRA_URL` and `JIRA_API_TOKEN` in env. Cloud uses basic auth with your account email and the token; Data Center takes the token as a bearer personal access token. Check your instance.
- **`mcp`** — a Jira (or Atlassian) MCP connector is connected in the session. Tool names vary by connector, so the verbs below name operations by what they do ("the connector's get-issue tool").

Project key and customfield IDs configured:

```yaml
capture: jira
jira:
  project: ENG
  issue_type_story: Story          # or Task
  epic_link_field: customfield_10014   # varies per instance — look it up
tracker:
  transport: mcp                   # optional; cli | rest | mcp
  status_map:                      # optional; Jira status names from your workflow
    in_progress: "In Progress"
    in_review: "In Review"
    done: "Done"
```

## Concept mapping

| Protocol | Jira |
|---|---|
| Roadmap | Initiative (if available) or parent Epic |
| Phase epic | Epic issue |
| Task | Story (default) or Task under the phase Epic |
| Dependency | Issue link of type `Blocks` (the prerequisite blocks the dependent) |
| Spec back-link | Description "Spec" section + label |
| Roadmap back-link | `Roadmap: docs/roadmap/<slug>/phases/phase-N.md` line in issue description |
| RID range (L3) | Label `rid-AUTH-001..003` (Jira labels can't have slashes) |
| Status | The workflow status, moved by transitions |

For roadmap plans, the cartridge creates one Epic per phase, with Stories/Tasks under each. If the Jira instance has Initiative support enabled, the roadmap itself becomes an Initiative containing the per-phase Epics. Otherwise, a top-level "parent Epic" labeled `roadmap-<slug>` does the same job. Single-slice plans use one Epic for the whole plan.

## Capabilities

```yaml
sub_issues: yes                    # stories sit under the Epic via parent / epic_link_field
project_fields: yes                # workflow status, via transitions
closes_keyword: no
issue_ref: '^[A-Z][A-Z0-9_]+-[0-9]+$'
transports: [cli, rest, mcp]
```

- `closes_keyword`: no closing keyword in a GitHub PR closes a Jira issue on its own. Some instances run a development integration that acts on issue keys in branches or PRs; FFFlow doesn't rely on it and still calls `close`.
- `issue_ref`: an issue key such as `PROJ-123`.

## Verbs

**Text goes through files.** Titles, bodies and comments carry plan, issue and review text, which can hold backticks, `$(…)` and quotes. Write each to a temp file with the Write tool. On the cli transport pass it as `"$(cat <file>)"` (command-substitution output isn't re-parsed) or the CLI's file flag if it has one (check the tool's docs); on rest and mcp, put it in the JSON payload or tool argument, never in a shell string. The `"<…>"` placeholders below mean that.

REST paths below are API v3. v3 takes descriptions and comment bodies as Atlassian Document Format; v2 (`/rest/api/2/...`) takes plain text. Translate at the boundary.

### create-epic

- cli: `jira issue create --type Epic --summary "Epic: <plan title>"`, with the body per protocol (`jira issue create --help` for the body flag).
- rest: `POST /rest/api/3/issue` with `fields: {project: {key}, issuetype: {name: "Epic"}, summary, description}`.
- mcp: the connector's create-issue tool, type Epic.

On re-capture, update the summary and description instead (`PUT /rest/api/3/issue/<key>`, the CLI's edit command, or the connector's edit-issue tool).

### create-task

- cli: `jira issue create --type Story --summary "T<N> — <task title>" --custom "<epic_link_field>=<epic-key>"`, with the body per protocol.
- rest: `POST /rest/api/3/issue` with `issuetype: {name: <issue_type_story>}`, `summary`, `description`, and either `parent: {key: <epic-key>}` or `<epic_link_field>: <epic-key>`, whichever your instance uses.
- mcp: the connector's create-issue tool, with the Epic as parent.

On re-capture, update as for `create-epic`.

### link

- cli: `jira issue link <dependent-key> <prerequisite-key> Blocks` (argument order per the CLI's docs).
- rest: `POST /rest/api/3/issueLink` with `type: {name: "Blocks"}` and the two keys as inward/outward issues.
- mcp: the connector's link-issues tool.

Whichever transport, the prerequisite must end up on the "blocks" side. Check the first link's direction on the issue before creating the rest. Also keep the `Depends on:` line in Working notes.

### view

- cli: `jira issue view <key>` (`--raw` for JSON where supported).
- rest: `GET /rest/api/3/issue/<key>?fields=summary,description,status,labels`.
- mcp: the connector's get-issue tool.

Done means `status.statusCategory.key` is `done`; anything else is open.

### list-children

JQL: `parent = <epic-key>` (older instances: `"Epic Link" = <epic-key>`). For `open`, append `AND statusCategory != Done`.

- cli: `jira issue list -q '<jql>'`.
- rest: `GET /rest/api/3/search/jql?jql=<jql>&fields=summary,status` (older instances: `/rest/api/3/search`).
- mcp: the connector's search tool with the JQL.

### comment

- cli: `jira issue comment add <key> "<text>"`.
- rest: `POST /rest/api/3/issue/<key>/comment`.
- mcp: the connector's add-comment tool.

### transition

Target status: `status_map.<key>`. Jira moves issues by transition, not by status name, so find the transition whose target status has that name. Already in that status → no-op.

- cli: `jira issue move <key> "<status>"`.
- rest: `GET /rest/api/3/issue/<key>/transitions`, pick the entry whose `to.name` is the status, then `POST` the same path with `{"transition": {"id": "<id>"}}`.
- mcp: the connector's get-transitions tool, then its transition-issue tool.

If no available transition reaches the status from where the issue is now, stop and report the current status and the reachable ones. Don't chain through intermediate statuses.

### close

Skip if `view` says done. Otherwise run `comment`, then move the issue to:

- `status_map.done`, when set (as in `transition`), or
- the one available transition whose target `statusCategory.key` is `done`. None, or more than one → ask the user which.

## Capture specifics

### Update epic body

After all tasks exist, edit epic description (`create-epic`'s update form) and replace `<TBD>` placeholders with real keys (`ENG-101`).

### Write captured.json

```json
{
  "backend": "jira",
  "epic": "https://<host>/browse/ENG-100",
  "tasks": {
    "task-1": "https://<host>/browse/ENG-101"
  },
  "captured_at": "<UTC ISO>"
}
```

### Body shape notes

- The `Branch:` line in Working notes uses the issue key: `task/<plan-slug>/<ENG-101>-<short-title>`.

### Custom fields

Customfield IDs vary per instance. Declare what we need in `.ffflow/config.yaml`:
- `epic_link_field` — required on instances that link stories to epics by custom field rather than `parent`.
- `spec_field` — optional, a dedicated text field for the spec back-link. Falls back to the description body if not configured.

## Anti-patterns

- Don't hardcode customfield IDs, transition IDs or status names. They vary; status names come from `status_map`.
- Don't use Subtasks for FFFlow tasks. Subtasks are second-class in Jira; use Stories or Tasks under an Epic.
- Don't transition during capture. Only the work skills transition, and only per `tracker.status_map`.
- Don't name MCP tools literally. Connectors differ; describe the operation.
- Don't restate the protocol — it lives in `plan-capture`.
