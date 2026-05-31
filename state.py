"""
state.py - The single ProcessState that flows through the entire graph.

Three categories of fields:
1. Fixed fields  - every process/capability run has these
2. Capability results - typed list, parallel-safe via operator.add
3. Working state - flexible dict for inter-capability data flow
"""

from typing import Any, Optional
from typing_extensions import TypedDict, Annotated
import operator


class CapabilityResult(TypedDict):
    """Output of one capability invocation."""
    capability_id: str
    resource_id: str
    status: str                 # HEALTHY | DEGRADED | CRITICAL | UNREACHABLE
    output: dict[str, Any]      # all OUTPUT fields from the capability file


class ProcessState(TypedDict):

    # ── Identity ────────────────────────────────────────────────────────────
    run_id: str
    process_id: Optional[str]       # set for process runs
    capability_id: Optional[str]    # set for direct capability calls
    is_direct_capability: bool      # tells entry_router which path to take

    # ── Inputs ──────────────────────────────────────────────────────────────
    trigger_inputs: dict[str, Any]  # raw inputs from trigger or user
    resolved_inputs: dict[str, Any] # after extraction, defaults, discovery

    # ── Loaded runbooks ─────────────────────────────────────────────────────
    process_runbook: Optional[dict[str, Any]]
    current_capability: Optional[dict[str, Any]]  # capability loaded for current invocation

    # ── Step execution ──────────────────────────────────────────────────────
    steps_plan: list[dict[str, Any]]    # parsed from process STEPS section
    current_step_index: int             # which step we are on
    current_invocation: Optional[dict]  # which capability+resource is executing now

    # ── Working state ────────────────────────────────────────────────────────
    # Capability outputs land here by field name.
    # Next capability reads from here by field name.
    # This is how inter-capability data flow works.
    working_state: dict[str, Any]

    # ── Capability results ───────────────────────────────────────────────────
    # operator.add makes this parallel-safe — nodes append, never overwrite
    capability_results: Annotated[list[CapabilityResult], operator.add]

    # ── Control flow ─────────────────────────────────────────────────────────
    pending_confirm_tool: Optional[str]  # tool name awaiting human approval
    approval_received: Optional[bool]

    # ── Final outputs ────────────────────────────────────────────────────────
    overall_status: Optional[str]   # HEALTHY | DEGRADED | CRITICAL
    report_url: Optional[str]
    output_metadata: dict[str, Any]
    error: Optional[str]

    # ── Routing signal ───────────────────────────────────────────────────────
    # Set by each node to tell the graph where to go next.
    # Values: "next_step" | "invoke_capability" | "discover" |
    #         "confirm_before" | "rollup" | "on_finding" | "calls" |
    #         "output" | "clarify_inputs"
    routing: str
