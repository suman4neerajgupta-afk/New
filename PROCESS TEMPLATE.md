# Process: [Name]

-----

## id: [unique-kebab-case-id]
version: 1.0.0
owner: [team-name]
last_modified: [YYYY-MM-DD]
changed_by: [author]
approval_channel: [slack-channel or queue-url]

> One sentence. What this process orchestrates and when it runs.

-----

## INPUTS

|Field        |Required|Default|Description                     |
|-------------|--------|-------|--------------------------------|
|`environment`|yes     |—      |Which environment to run against|

-----

## STEPS

> Orchestration only. Reference capabilities by their id.
> Never embed thresholds or tool names here.

### 1. [Phase name]

- If [input] is absent: [how to resolve or abort]

### 2. [Phase name] (parallel)

- Run `[capability-id]` for each item in `[input_field]`
- Run `[capability-id]` passing `[relevant inputs]`

### 3. Roll up overall status

- If any result is CRITICAL → overall status is CRITICAL
- Else if any result is DEGRADED or UNREACHABLE → overall status is DEGRADED
- Else → overall status is HEALTHY

-----

## ON FINDING

### Always

- [what always happens]

### If degraded

- [what happens when degraded]

### If critical

- [what happens when critical]

### CONFIRM BEFORE

> LangGraph supervisor interrupts and routes to `approval_channel`.
> Tool names must exactly match the capabilities registry.

- `[exact-mcp-tool-name]`

-----

## OUTPUT

|Field           |Description                                                      |
|----------------|-----------------------------------------------------------------|
|`overall_status`|Roll-up status across all checks — HEALTHY, DEGRADED, or CRITICAL|
|`report_url`    |Link to the posted report                                        |

-----

## CALLS

> Leave out if this process is self-contained.

|If                           |Call Process  |Pass These Inputs                                |
|-----------------------------|--------------|-------------------------------------------------|
|`[output_field is not empty]`|`[process-id]`|`param=output_field`, `environment`, `report_url`|