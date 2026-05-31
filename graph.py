"""
graph.py — Main LangGraph runbook execution graph.

Two entry points, one shared execution path.

Node summary and LLM usage:
  entry_router        — Python only  — routes to process or capability path
  load_process        — Python only  — loads runbook, checks inputs
  clarify_inputs      — LLM (Haiku)  — extracts inputs from conversation
  execute_step        — LLM (Sonnet) — supervisor decides what to invoke next
  invoke_capability   — LLM (Sonnet) — worker executes one capability
  discover            — Python only  — calls MCP tool for auto-discovery
  rollup              — Python only  — computes overall_status
  confirm_before      — Python only  — LangGraph interrupt for human approval
  on_finding          — Python only  — routes ON FINDING actions
  calls               — Python only  — evaluates CALLS conditions
  output              — Python only  — assembles final OUTPUT fields
"""

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from state import ProcessState
from nodes.entry_router import entry_router_node, route_from_entry
from nodes.load_process import load_process_node, route_from_load_process
from nodes.clarify_inputs import clarify_inputs_node, route_from_clarify
from nodes.execute_step import execute_step_node, route_from_execute_step
from nodes.invoke_capability import invoke_capability_node, route_from_invoke_capability
from nodes.deterministic_nodes import (
    discover_node, route_from_discover,
    rollup_node, route_from_rollup,
    confirm_before_node, route_from_confirm_before,
    on_finding_node, route_from_on_finding,
    calls_node, route_from_calls,
    output_node,
)


def build_graph() -> StateGraph:

    g = StateGraph(ProcessState)

    # ── Register all nodes ──────────────────────────────────────────────────
    g.add_node("entry_router",      entry_router_node)
    g.add_node("load_process",      load_process_node)
    g.add_node("clarify_inputs",    clarify_inputs_node)
    g.add_node("execute_step",      execute_step_node)
    g.add_node("invoke_capability", invoke_capability_node)
    g.add_node("discover",          discover_node)
    g.add_node("rollup",            rollup_node)
    g.add_node("confirm_before",    confirm_before_node)
    g.add_node("on_finding",        on_finding_node)
    g.add_node("calls",             calls_node)
    g.add_node("output",            output_node)

    # ── Entry point ─────────────────────────────────────────────────────────
    g.set_entry_point("entry_router")

    # ── entry_router → process path or direct capability path ───────────────
    g.add_conditional_edges("entry_router", route_from_entry, {
        "load_process":      "load_process",
        "invoke_capability": "invoke_capability",
    })

    # ── load_process → execute_step or clarify_inputs ───────────────────────
    g.add_conditional_edges("load_process", route_from_load_process, {
        "execute_step":   "execute_step",
        "clarify_inputs": "clarify_inputs",
    })

    # ── clarify_inputs → load_process (loop until resolved) ─────────────────
    g.add_conditional_edges("clarify_inputs", route_from_clarify, {
        "load_process": "load_process",
        "execute_step": "execute_step",
    })

    # ── execute_step → invoke_capability, discover, rollup, or loop ─────────
    g.add_conditional_edges("execute_step", route_from_execute_step, {
        "invoke_capability": "invoke_capability",
        "discover":          "discover",
        "confirm_before":    "confirm_before",
        "rollup":            "rollup",
        "execute_step":      "execute_step",  # next step in same process
    })

    # ── invoke_capability → back to execute_step or final output ────────────
    g.add_conditional_edges("invoke_capability", route_from_invoke_capability, {
        "execute_step": "execute_step",
        "output":       "output",
    })

    # ── discover → back to execute_step ─────────────────────────────────────
    g.add_conditional_edges("discover", route_from_discover, {
        "execute_step": "execute_step",
        "output":       "output",      # if discovery fails → abort
    })

    # ── confirm_before → back to execute_step ───────────────────────────────
    # execute_step checks approval_received and decides whether to proceed
    g.add_conditional_edges("confirm_before", route_from_confirm_before, {
        "execute_step": "execute_step",
    })

    # ── rollup → on_finding ─────────────────────────────────────────────────
    g.add_conditional_edges("rollup", route_from_rollup, {
        "on_finding": "on_finding",
    })

    # ── on_finding → back to execute_step (runs post-report, notifications) ─
    g.add_conditional_edges("on_finding", route_from_on_finding, {
        "execute_step": "execute_step",
    })

    # ── calls → output ──────────────────────────────────────────────────────
    g.add_conditional_edges("calls", route_from_calls, {
        "output": "output",
    })

    # ── output → END ────────────────────────────────────────────────────────
    g.add_edge("output", END)

    return g


# ── Compile with checkpointing (required for confirm_before interrupts) ───────
checkpointer = MemorySaver()
runbook_graph = build_graph().compile(
    checkpointer=checkpointer,
    interrupt_before=["confirm_before"],
)


# ── Public API ────────────────────────────────────────────────────────────────

def run_process(process_id: str, trigger_inputs: dict, run_id: str) -> dict:
    """Invoke a full process run."""
    initial_state = _base_state(run_id)
    initial_state.update({
        "process_id": process_id,
        "is_direct_capability": False,
        "trigger_inputs": trigger_inputs,
    })
    config = {"configurable": {"thread_id": run_id}}
    result = runbook_graph.invoke(initial_state, config=config)
    return result["output_metadata"]


def run_capability(capability_id: str, inputs: dict, run_id: str) -> dict:
    """Invoke a single capability directly — no process wrapper."""
    initial_state = _base_state(run_id)
    initial_state.update({
        "capability_id": capability_id,
        "is_direct_capability": True,
        "trigger_inputs": inputs,
        "working_state": dict(inputs),
    })
    config = {"configurable": {"thread_id": run_id}}
    result = runbook_graph.invoke(initial_state, config=config)
    return result["output_metadata"]


def resume_after_approval(run_id: str, approved: bool) -> dict:
    """Resume a run after a CONFIRM BEFORE interrupt."""
    config = {"configurable": {"thread_id": run_id}}
    result = runbook_graph.invoke(
        {"approval_received": approved, "pending_confirm_tool": None},
        config=config,
    )
    return result["output_metadata"]


def _base_state(run_id: str) -> dict:
    return {
        "run_id": run_id,
        "process_id": None,
        "capability_id": None,
        "is_direct_capability": False,
        "trigger_inputs": {},
        "resolved_inputs": {},
        "process_runbook": None,
        "current_capability": None,
        "steps_plan": [],
        "current_step_index": 0,
        "current_invocation": None,
        "working_state": {},
        "capability_results": [],
        "pending_confirm_tool": None,
        "approval_received": None,
        "overall_status": None,
        "report_url": None,
        "output_metadata": {},
        "error": None,
        "routing": "",
    }
