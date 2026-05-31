# Process: System Health Check

-----

## id: platform-system-health-check
version: 1.0.0
owner: platform-ops
last_modified: 2026-05-27
changed_by: platform-ops
approval_channel: “#platform-approvals”

> Orchestrates a full health check across microservices, databases,
> and the Polypaths gateway. Delegates all check logic to capabilities.

-----

## INPUTS

|Field              |Required|Default               |Description                                          |
|-------------------|--------|----------------------|-----------------------------------------------------|
|`environment`      |yes     |—                     |Which environment to check                           |
|`polypaths_cluster`|yes     |—                     |Polypaths cluster to check, e.g. gateway-prod-us-east|
|`service_list`     |no      |discover automatically|Services to check                                    |
|`db_instance_list` |no      |discover automatically|Databases to check                                   |
|`on_call_group`    |no      |—                     |PagerDuty group to page if critical                  |

-----

## STEPS

### 1. Discover

- If `service_list` is absent: discover all services for `environment`
- If `db_instance_list` is absent: discover all DB instances for `environment`
- If either returns empty: abort — overall status CRITICAL,
  reason “Resource discovery failed for environment”

### 2. Check all components (parallel)

- Run `check-microservice-health` for each service in `service_list`
- Run `check-database-health` for each DB in `db_instance_list`
- Run `check-polypaths-health` for `polypaths_cluster`,
  passing microservice findings as `microservice_findings`

### 3. Enrich flagged resources

- For every resource whose status is not HEALTHY:
  run `get-active-alerts` and attach results to that resource’s findings

### 4. Roll up overall status

- If any result is CRITICAL → overall status is CRITICAL
- Else if any result is DEGRADED or UNREACHABLE → overall status is DEGRADED
- Else → overall status is HEALTHY

### 5. Report

- Run `post-report` with all findings and overall status

-----

## ON FINDING

### Always

- Run `post-report`

### If degraded

- Run `send-notification` with channel=slack, severity=warning,
  summary=one paragraph summary of findings, report_url from post-report output

### If critical

- Run `send-notification` with channel=slack, severity=critical,
  summary=one paragraph summary of findings, report_url from post-report output
- Run `send-notification` with channel=pagerduty, severity=critical,
  on_call_group=`on_call_group`, report_url from post-report output

### CONFIRM BEFORE

> LangGraph supervisor interrupts and routes to approval_channel.
> Do not invoke these tools until approval is received.

- `restart_k8s_pod`
- `rollback_deployment`

-----

## OUTPUT

|Field                  |Description                                                      |
|-----------------------|-----------------------------------------------------------------|
|`overall_status`       |Roll-up status across all checks — HEALTHY, DEGRADED, or CRITICAL|
|`unhealthy_services`   |Services whose status is not HEALTHY                             |
|`critical_databases`   |Databases that hit a CRITICAL threshold                          |
|`open_circuit_breakers`|Polypaths routes with open circuit breakers                      |
|`probable_cause`       |Likely root cause of gateway issues; null if not identified      |
|`report_url`           |Link to the posted report                                        |

-----

## CALLS

|If                                    |Call Process             |Pass These Inputs                                                                   |
|--------------------------------------|-------------------------|------------------------------------------------------------------------------------|
|`[unhealthy_services is not empty]`   |`service-deep-dive`      |`service_name=unhealthy_services`, `environment`, `report_url`                      |
|`[critical_databases is not empty]`   |`db-incident`            |`db_instance_id=critical_databases`, `environment`, `report_url`                    |
|`[open_circuit_breakers is not empty]`|`polypaths-investigation`|`failed_routes=open_circuit_breakers`, `probable_cause`, `environment`, `report_url`|