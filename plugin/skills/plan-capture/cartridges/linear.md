---
name: linear
port: tracker
ffflow: ">=0.5.0"
provides: [create-epic, create-task, link, view, list-children, comment, transition, close]
---
# Capture cartridge: Linear

## Purpose

Linear backend for the tracker protocol defined in `plan-capture`. Capture creates one Project + N Issues; the work skills read, transition and close them.

## When to invoke

Loaded by `plan-capture`, `work-issue`, `work-epic` and `work-fanout` when `.ffflow/config.yaml` has `capture: linear`.

## Prerequisites

One transport, picked by `tracker.transport` (default `cli`):

- **`cli`** — a Linear CLI, authenticated (`linear auth status` or your CLI's equivalent). Several Linear CLIs exist and their flags differ; check yours with `--help`, and use `rest` for a verb it lacks.
- **`rest`** — Linear's GraphQL API: `POST https://api.linear.app/graphql` with header `Authorization: <LINEAR_API_KEY>`. (Linear's HTTP API is GraphQL; `rest` names the plain-HTTP transport.)
- **`mcp`** — a Linear MCP connector is connected in the session. Tool names vary by connector, so the verbs below name operations by what they do.

Team identifier configured:

```yaml
capture: linear
linear:
  team_id: ENG
  project_template: ffflow-epic        # optional
tracker:
  transport: rest                      # optional; cli | rest | mcp
  status_map:                          # optional; workflow state names of the team
    in_progress: "In Progress"
    in_review: "In Review"
    done: "Done"
```

## Concept mapping

| Protocol | Linear |
|---|---|
| Roadmap | Project (top-level) |
| Phase epic | Sub-project (or labeled group within the project) |
| Task | Issue |
| Dependency | Issue relation (`blocks`) — first-class in Linear |
| Spec back-link | "Spec" section in issue description + label |
| Roadmap back-link | `Roadmap: docs/roadmap/<slug>/phases/phase-N.md` line in issue description |
| RID range (L3) | Label `rid/AUTH-001..003` (slashes OK in Linear labels) |
| Status | The team's workflow state |

Linear's hierarchy (Project → sub-project → Issue) maps naturally to (Roadmap → Phase → Task). For single-slice plans (no roadmap), use a single Project for the plan with Issues directly under it.

## Capabilities

```yaml
sub_issues: no                       # tasks belong to the epic's Project; Linear sub-issues unused
project_fields: yes                  # workflow states
closes_keyword: integration-only
issue_ref: '^[A-Z][A-Z0-9]*-[0-9]+$'
transports: [cli, rest, mcp]
```

- `closes_keyword`: only with Linear's GitHub integration installed, which moves issues named in a PR (e.g. `Fixes ENG-7`) when it merges. FFFlow doesn't rely on it: it references the id and still calls `close`, which no-ops if the integration already finished the issue.
- `issue_ref`: an identifier such as `ENG-7`.

## Verbs

**Text goes through files.** Titles, bodies and comments carry plan, issue and review text, which can hold backticks, `$(…)` and quotes. Write each to a temp file with the Write tool. On the cli transport pass it as `"$(cat <file>)"` (command-substitution output isn't re-parsed) or the CLI's file flag if it has one (check the tool's docs); on rest and mcp, put it in the JSON payload or tool argument, never in a shell string. The `"<…>"` placeholders below mean that.

### create-epic

- cli: `linear project create --team <team-id> --name "Epic: <plan title>" --description "<epic body per protocol>"`.
- rest: `mutation { projectCreate(input: { name, description, teamIds: [<team-uuid>] }) { project { id url } } }`.
- mcp: the connector's create-project tool.

On re-capture, update with `projectUpdate` (or the CLI's / connector's equivalent).

### create-task

- cli: `linear issue create --team <team-id> --project <project-id> --title "T<N> — <task title>" --description "<task body per protocol>" --label ffflow-task`.
- rest: `mutation { issueCreate(input: { teamId, projectId, title, description, labelIds }) { issue { identifier url } } }`.
- mcp: the connector's create-issue tool, with the project.

On re-capture, update with `issueUpdate`.

### link

The prerequisite blocks the dependent.

- cli: `linear issue relation --type blocks --from <prerequisite> --to <dependent>` (check your CLI's docs).
- rest: `mutation { issueRelationCreate(input: { issueId: <prerequisite>, relatedIssueId: <dependent>, type: blocks }) { success } }`.
- mcp: the connector's create-relation tool.

### view

- cli: the CLI's issue-view command for `<identifier>`.
- rest: `query { issue(id: "<identifier>") { identifier title description url state { name type } project { id } } }`.
- mcp: the connector's get-issue tool.

Done means `state.type` is `completed` or `canceled`; anything else is open.

### list-children

- cli: the CLI's issue-list command filtered to the project.
- rest: `query { project(id: "<project-id>") { issues { nodes { identifier title state { name type } } } } }`. For `open`, drop nodes whose `state.type` is `completed` or `canceled`.
- mcp: the connector's list-issues tool, filtered to the project.

### comment

- cli: the CLI's comment command.
- rest: `mutation { commentCreate(input: { issueId: "<issue-id>", body: "<text>" }) { success } }`.
- mcp: the connector's add-comment tool.

### transition

Target state: `status_map.<key>`. Already there → no-op.

- rest: look the state up by name, then set it:
  ```graphql
  query { workflowStates(filter: { team: { key: { eq: "<team-id>" } }, name: { eq: "<state>" } }) { nodes { id } } }
  mutation { issueUpdate(id: "<issue-id>", input: { stateId: "<state-id>" }) { success } }
  ```
- cli: the CLI's state-update command, if it has one; otherwise `rest`.
- mcp: the connector's update-issue tool, setting the state.

No state with that name → stop and report the team's states. Don't create one.

### close

Skip if `view` says done. Otherwise run `comment`, then move the issue to `status_map.done` when set, else to the team's state with `type: completed` (filter `workflowStates` on `type`). More than one completed state → ask the user which.

## Capture specifics

### Update project body with real Linear IDs

After all issues exist, edit project description (`create-epic`'s update form) and replace task placeholders with real Linear IDs (`ENG-101`, etc.).

### Write captured.json

```json
{
  "backend": "linear",
  "epic": "https://linear.app/<workspace>/project/<slug>-<short-id>",
  "tasks": {
    "task-1": "https://linear.app/<workspace>/issue/ENG-101"
  },
  "captured_at": "<UTC ISO>"
}
```

## Anti-patterns

- Don't map FFFlow's spec back-link to Linear's `parent` field. Use the description — `parent` is for organizational hierarchy.
- Don't touch cycles or milestones. Out of scope.
- Don't transition during capture. Only the work skills transition, and only per `tracker.status_map`.
- Don't name MCP tools literally. Connectors differ; describe the operation.
- Don't restate the protocol — it lives in `plan-capture`.
