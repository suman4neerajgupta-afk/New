# Capability: Get Active Alerts

-----

## id: get-active-alerts
version: 1.0.0
owner: platform-ops
last_modified: 2026-05-27

> Pulls all firing monitoring alerts for a single resource.
> Call for any resource whose status is not HEALTHY.
> Reusable by any process that needs alert context for its report.

-----

## INPUTS

|Field             |Required|Default|Description                                               |
|------------------|--------|-------|----------------------------------------------------------|
|`resource_id`     |yes     |—      |Service name, database instance ID, or cluster ID to check|
|`lookback_minutes`|no      |60     |How far back to look for alerts                           |

-----

## WHAT TO CHECK

**Tool:** `monitoring-mcp_get_active_alerts`

- Retrieve all alerts with `[alert_status == FIRING]` for the given resource
- Include alert ID, severity, message, and time fired

-----

## OUTPUT

|Field          |Description                                                         |
|---------------|--------------------------------------------------------------------|
|`resource_id`  |Resource that was queried                                           |
|`firing_alerts`|List of firing alerts, each with id, severity, message, and fired_at|
|`alert_count`  |Total number of firing alerts                                       |