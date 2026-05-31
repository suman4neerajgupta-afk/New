# Capability: Send Notification

-----

## id: send-notification
version: 1.0.0
owner: platform-ops
last_modified: 2026-05-27

> Sends an alert notification via Slack or PagerDuty.
> Reusable by any process that needs to notify humans of findings.

-----

## INPUTS

|Field          |Required|Default|Description                                                   |
|---------------|--------|-------|--------------------------------------------------------------|
|`channel`      |yes     |—      |Where to send — slack or pagerduty                            |
|`severity`     |yes     |—      |How urgent — warning or critical                              |
|`summary`      |yes     |—      |Plain-text summary of findings                                |
|`report_url`   |yes     |—      |Link to the full report                                       |
|`on_call_group`|no      |—      |PagerDuty rotation to page; required when channel is pagerduty|

-----

## WHAT TO DO

**Tool:** `notify-mcp_send_alert`

- Send to the specified channel with severity, summary, and report link
- If channel is pagerduty and on_call_group is not provided: abort with a clear error

-----

## OUTPUT

|Field              |Description                               |
|-------------------|------------------------------------------|
|`notification_sent`|Whether delivery succeeded — true or false|
|`channel`          |Channel that was notified                 |