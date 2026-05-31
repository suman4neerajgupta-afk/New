"""
deterministic_nodes.py

All nodes that use pure Python — no LLM.
These are the nodes where determinism matters more than reasoning.

Nodes:
- discover_node       — calls discovery MCP tool to populate missing lists
- rollup_node         — computes overall_status from capability_results
- confirm_before_node — LangGraph interrupt for human approval
- on_finding_node     — executes ON FINDING rules
- calls_node          — evaluates CALLS table, spawns child processes
- output_node         — assembles final OUTPUT fields
"""

from langgraph.state import ProcessState
from langgraph.types import interrupt
from typing import Any


# ─── Discover Node ────────────────────────────────────────────────────────────

def discover_node(state: ProcessState) -> dict:
    """
    Auto-discover resource lists for inputs declared as "discover automatically".
    Calls the appropriate MCP tool directly — no LLM needed.

    In production: calls infra-mcp_list_services or db-mcp_list_instances.
    Updates working_state with the discovered list.
    """

    invocation = state["current_invocation"]
    discover_target = invocation.get("discover_target")  # e.g. "service_list"
    environment = state["working_state"].get("environment", "prod")

    # In production: call the actual MCP tool
    # discovered = mcp_client.call("infra-mcp_list_services", {"environment": environment})
    # For now: placeholder that would be replaced with real MCP call
    discovered = _call_discovery_tool(discover_target, environment)

    if not discovered:
        return {
            "error": f"Discovery returned empty list for {discover_target}",
            "overall_status": "CRITICAL",
            "routing": "output",
        }

    updated_ws = dict(state["working_state"])
    updated_ws[discover_target] = discovered

    return {
        "working_state": updated_ws,
        "routing": "execute_step",
    }


def _call_discovery_tool(target: str, environment: str) -> list:
    """Maps discovery target to the right MCP tool call."""
    tool_map = {
        "service_list": "infra-mcp_list_services",
        "db_instance_list": "db-mcp_list_instances",
    }
    # In production: call mcp_client.call(tool_map[target], {"environment": environment})
    return []  # placeholder


# ─── Rollup Node ──────────────────────────────────────────────────────────────

def rollup_node(state: ProcessState) -> dict:
    """
    Compute overall_status from all capability_results.
    Priority order: CRITICAL > DEGRADED > UNREACHABLE > HEALTHY
    Pure Python — deterministic, no LLM.

    Also builds summary collections used by CALLS conditions:
    unhealthy_services, critical_databases, open_circuit_breakers
    """

    results = state["capability_results"]
    priority = ["CRITICAL", "DEGRADED", "UNREACHABLE", "HEALTHY"]

    overall = "HEALTHY"
    for p in priority:
        if any(r["status"] == p for r in results):
            overall = p
            break

    # Build CALLS condition keys — pure Python aggregation
    unhealthy_services = [
        r["resource_id"] for r in results
        if r["capability_id"] == "check-microservice-health"
        and r["status"] != "HEALTHY"
    ]

    critical_databases = [
        r["resource_id"] for r in results
        if r["capability_id"] == "check-database-health"
        and r["status"] == "CRITICAL"
    ]

    polypaths = next(
        (r for r in results if r["capability_id"] == "check-polypaths-health"),
        None
    )
    open_circuit_breakers = (
        polypaths["output"].get("open_circuit_breakers", []) if polypaths else []
    )
    probable_cause = (
        polypaths["output"].get("probable_cause") if polypaths else None
    )

    updated_ws = {
        **state["working_state"],
        "overall_status": overall,
        "unhealthy_services": unhealthy_services,
        "critical_databases": critical_databases,
        "open_circuit_breakers": open_circuit_breakers,
        "probable_cause": probable_cause,
    }

    return {
        "overall_status": overall,
        "working_state": updated_ws,
        "routing": "on_finding",
    }


# ─── Confirm Before Node ──────────────────────────────────────────────────────

def confirm_before_node(state: ProcessState) -> dict:
    """
    LangGraph interrupt — pauses execution until a human approves.

    The interrupt value is routed to the process's approval_channel.
    When the human approves, LangGraph resumes from this checkpoint.
    When the human rejects, the tool invocation is skipped.

    No LLM — the decision is human, not model.
    """

    tool = state["pending_confirm_tool"]
    approval_channel = state["process_runbook"]["metadata"].get(
        "approval_channel", "#platform-approvals"
    )

    # LangGraph pauses here — sends the interrupt value to the caller
    human_response = interrupt({
        "message": f"Approval required before invoking `{tool}`",
        "approval_channel": approval_channel,
        "run_id": state["run_id"],
        "tool": tool,
        "context": {
            "environment": state["working_state"].get("environment"),
            "overall_status": state.get("overall_status"),
        }
    })

    approved = human_response.get("approved", False)

    return {
        "approval_received": approved,
        "pending_confirm_tool": None,
        # If approved: go back to execute_step to retry the invocation
        # If rejected: go back to execute_step to skip and continue
        "routing": "execute_step",
    }


# ─── On Finding Node ──────────────────────────────────────────────────────────

def on_finding_node(state: ProcessState) -> dict:
    """
    Execute ON FINDING rules based on overall_status.
    Pure Python routing — reads the on_finding section and
    dispatches the right capability invocations.

    The actual capability calls (post-report, send-notification)
    go back through invoke_capability_node — they are capabilities
    just like any other. This node just decides which ones to call.
    """

    overall = state["overall_status"]
    ws = state["working_state"]
    runbook = state["process_runbook"]

    # Build the queue of ON FINDING capability invocations
    # These will be added to steps_plan and executed via execute_step
    on_finding_steps = []

    # Always — post report
    on_finding_steps.append({
        "capability_id": "post-report",
        "resource_id": "_single",
        "passing": ["overall_status", "environment", "findings"],
    })

    # If degraded or critical — Slack notification
    if overall in ["DEGRADED", "CRITICAL"]:
        on_finding_steps.append({
            "capability_id": "send-notification",
            "resource_id": "_single",
            "passing": ["report_url"],
            "extra_inputs": {
                "channel": "slack",
                "severity": "warning" if overall == "DEGRADED" else "critical",
            }
        })

    # If critical — also PagerDuty
    if overall == "CRITICAL" and ws.get("on_call_group"):
        on_finding_steps.append({
            "capability_id": "send-notification",
            "resource_id": "_single",
            "passing": ["report_url", "on_call_group"],
            "extra_inputs": {
                "channel": "pagerduty",
                "severity": "critical",
            }
        })

    # Append on_finding steps to the remaining plan
    updated_plan = state["steps_plan"] + on_finding_steps

    return {
        "steps_plan": updated_plan,
        "routing": "execute_step",  # execute_step handles these like any other step
    }


# ─── Calls Node ───────────────────────────────────────────────────────────────

def calls_node(state: ProcessState) -> dict:
    """
    Evaluate CALLS table conditions against working_state.
    Pure Python — conditions are simple boolean checks on state values.
    Spawns child process runs for matched conditions.

    No LLM — conditions are deterministic field checks.
    """

    calls = state["process_runbook"].get("calls", [])
    ws = state["working_state"]
    spawned = []

    for call in calls:
        condition = call.get("If", "").strip("`[]")
        child_id = call.get("Call Process", "").strip()
        pass_inputs_raw = call.get("Pass These Inputs", "")

        if _evaluate_condition(condition, ws):
            child_inputs = _resolve_child_inputs(pass_inputs_raw, ws)
            spawned.append({
                "process_id": child_id,
                "trigger_inputs": child_inputs,
            })
            # In production: spawn child subgraph here
            # runbook_graph.invoke({process_id: child_id, trigger_inputs: child_inputs})

    return {
        "working_state": {**ws, "spawned_calls": spawned},
        "routing": "output",
    }


def _evaluate_condition(condition: str, ws: dict) -> bool:
    """Evaluate CALLS conditions. Simple boolean checks — no LLM."""
    import re

    match = re.match(r"(\w+) is not empty", condition)
    if match:
        return bool(ws.get(match.group(1)))

    match = re.match(r"(\w+) is empty", condition)
    if match:
        return not bool(ws.get(match.group(1)))

    match = re.match(r"(\w+)\s*==\s*(.+)", condition)
    if match:
        return str(ws.get(match.group(1), "")) == match.group(2).strip().strip("\"'")

    return False


def _resolve_child_inputs(pass_inputs_raw: str, ws: dict) -> dict:
    """Resolve Pass These Inputs column into actual values from working_state."""
    resolved = {}
    for part in pass_inputs_raw.split(","):
        part = part.strip()
        if "=" in part:
            param, _, source = part.partition("=")
            resolved[param.strip()] = ws.get(source.strip())
        else:
            key = part.strip("`")
            resolved[key] = ws.get(key)
    return resolved


# ─── Output Node ──────────────────────────────────────────────────────────────

def output_node(state: ProcessState) -> dict:
    """
    Assemble final OUTPUT fields from working_state.
    Only returns keys declared in the process OUTPUT section.
    Nothing else leaks out.

    No LLM — pure field extraction from working_state.
    """

    output_schema = state["process_runbook"].get("output_metadata", []) if state.get("process_runbook") else []
    ws = state["working_state"]

    output = {}
    for field in output_schema:
        key = field.get("Field", "").strip("`")
        if key:
            output[key] = ws.get(key)

    if state.get("error"):
        output["error"] = state["error"]

    return {"output_metadata": output}


# ─── Routing functions ────────────────────────────────────────────────────────

def route_from_discover(state: ProcessState) -> str:
    return state["routing"]

def route_from_rollup(state: ProcessState) -> str:
    return state["routing"]

def route_from_confirm_before(state: ProcessState) -> str:
    return state["routing"]

def route_from_on_finding(state: ProcessState) -> str:
    return state["routing"]

def route_from_calls(state: ProcessState) -> str:
    return state["routing"]
