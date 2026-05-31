# Capability: [Name]

-----

## id: [unique-kebab-case-id]
version: 1.0.0
owner: [team-name]
last_modified: [YYYY-MM-DD]

> One sentence. What this capability checks or does, and when to reuse it.

-----

## INPUTS

|Field        |Required|Default|Description       |
|-------------|--------|-------|------------------|
|`environment`|yes     |—      |Target environment|

-----

## WHAT TO CHECK

**Tool:** `[mcp-tool-name]`

- Check: [what to look at in plain English]
- Flag if: `[metric > threshold]`
- Flag if: `[condition]` — but first check `[context]`; if true, downgrade to DEGRADED

-----

## OUTPUT

|Field   |Description                                                 |
|--------|------------------------------------------------------------|
|`status`|Overall result — HEALTHY, DEGRADED, CRITICAL, or UNREACHABLE|