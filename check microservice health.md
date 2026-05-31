# Capability: Check Microservice Health

-----

## id: check-microservice-health
version: 1.0.0
owner: platform-ops
last_modified: 2026-05-27

> Checks runtime health of a single microservice.
> Reusable by any process that needs service health status.

-----

## INPUTS

|Field         |Required|Default|Description                      |
|--------------|--------|-------|---------------------------------|
|`service_name`|yes     |—      |Name of the microservice to check|
|`environment` |yes     |—      |Target environment               |

-----

## WHAT TO CHECK

**Tool:** `infra-mcp_get_service_health`

- Check: runtime status, error rate, uptime, and per-pod health
- Flag if: `[error_rate > 1%]`
- Flag if: `[status == UNREACHABLE]` after exactly one retry
- Flag if: any pod shows `[pod_status != HEALTHY]`

-----

## OUTPUT

|Field           |Description                                                   |
|----------------|--------------------------------------------------------------|
|`service_name`  |Name of the service checked                                   |
|`status`        |Evaluated result — HEALTHY, DEGRADED, CRITICAL, or UNREACHABLE|
|`error_rate`    |Current error rate percentage                                 |
|`uptime_pct`    |Uptime percentage                                             |
|`unhealthy_pods`|Pods not in HEALTHY state; empty list if all healthy          |