# Capability: Check Database Health

-----

## id: check-database-health
version: 1.0.0
owner: platform-ops
last_modified: 2026-05-27

> Checks connectivity, replication, pool usage, disk, and backup state
> for a single database instance.
> Reusable by any process that needs database health status.

-----

## INPUTS

|Field           |Required|Default|Description                                      |
|----------------|--------|-------|-------------------------------------------------|
|`db_instance_id`|yes     |—      |Database instance to check, e.g. postgres-primary|
|`db_type`       |yes     |—      |Database type — postgres, mysql, redis, or mongo |
|`environment`   |yes     |—      |Target environment                               |

-----

## WHAT TO CHECK

**Tool:** `db-mcp_get_db_health`

- Check: connectivity, replication lag, connection pool usage, disk usage, last backup time
- Flag if: `[replication_lag > 30s]` — but first check whether a deployment occurred
  in the last hour; if yes, downgrade to DEGRADED rather than CRITICAL
- Flag if: `[connection_pool_utilization > 85%]`
- Flag if: `[disk_usage > 90%]` — mark CRITICAL regardless of all other indicators
- Flag if: `[last_backup_age > 24h]`

-----

## OUTPUT

|Field                    |Description                                      |
|-------------------------|-------------------------------------------------|
|`db_instance_id`         |Instance that was checked                        |
|`status`                 |Evaluated result — HEALTHY, DEGRADED, or CRITICAL|
|`replication_lag_seconds`|Current replication lag in seconds               |
|`disk_usage_pct`         |Current disk usage percentage                    |
|`connection_pool_pct`    |Current connection pool utilisation percentage   |
|`last_backup_age_hours`  |Hours since last successful backup               |