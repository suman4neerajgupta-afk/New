"""
execute_step.py

The supervisor node. Uses an LLM to read the current step from the
process STEPS section and decide what to do next.

This is the only node that uses an LLM for orchestration reasoning.
It handles one step at a time and sets routing for the graph.

Routing decisions:
  "discover"          → step needs auto-discovery of a resource list
  "invoke_capability" → step invokes a capability on one resource
  "rollup"            → all steps complete, time to roll up status
  "next_step"         → current step complete, move to next
"""

import json
from langgraph.state import ProcessState
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import SystemMessage, HumanMessage
from utils.runbook_loader import load_capability


supervisor_llm = ChatAnthropic(
    model="claude-sonnet-4-20250514",
    max_tokens=500,
)

SUPERVISOR_PROMPT = """
You are executing a production operations process runbook step by step.

Current working state (inputs and prior capability outputs):
{working_state}

Current step to execute:
{current_step}

Remaining steps after this one:
{remaining_steps}

Decide what to do next. Return JSON only:
{{
  "action": "discover | invoke_capability | skip | complete_step",
  "capability_id": "which capability to invoke (if action is invoke_capability)",
  "resource_id": "which specific resource (service name, db id etc)",
  "for_each": "working_state key containing list to loop over (if looping)",
  "passing": ["working_state keys to pass as inputs to the capability"],
  "collect_as": "working_state key to collect looped results under (if looping)",
  "reasoning": "one sentence"
}}

Rules:
- If the step says "discover automatically" and the list is missing: action = discover
- If the step says "run capability-id for each item": action = invoke_capability, set for_each
- If the step says "run capability-id" once: action = invoke_capability, set resource_id
- If step is the roll-up step: action = complete_step (Python handles roll-up)
- Never embed threshold logic — that lives in capability files
"""


def execute_step_node(state: ProcessState) -> dict:
    """
    Supervisor LLM reads the current step and decides what to invoke next.
    Maintains a pointer (current_step_index + invocation tracking)
    so it can loop over resources within one step.
    """

    steps_plan = state["steps_plan"]
    idx = state["current_step_index"]

    # All steps done
    if idx >= len(steps_plan):
        return {"routing": "rollup"}

    current_step = steps_plan[idx]

    # Check if this is a roll-up step — handle in Python, no LLM needed
    if _is_rollup_step(current_step):
        return {
            "current_step_index": idx + 1,
            "routing": "rollup",
        }

    # Check if all invocations in this step are complete
    if _step_complete(current_step, state):
        return {
            "current_step_index": idx + 1,
            "routing": "execute_step",  # move to next step
        }

    # Supervisor LLM decides what to do for this step
    remaining = steps_plan[idx + 1:] if idx + 1 < len(steps_plan) else []

    response = supervisor_llm.invoke([
        SystemMessage(content=SUPERVISOR_PROMPT.format(
            working_state=json.dumps(state["working_state"], indent=2),
            current_step=json.dumps(current_step, indent=2),
            remaining_steps=json.dumps(remaining, indent=2),
        )),
        HumanMessage(content="What should I do for this step?"),
    ])

    try:
        decision = json.loads(response.content)
    except json.JSONDecodeError:
        return {"error": "Supervisor could not parse step", "routing": "output"}

    action = decision.get("action")

    if action == "discover":
        return {
            "current_invocation": decision,
            "routing": "discover",
        }

    if action == "invoke_capability":
        capability_id = decision.get("capability_id")

        # Load the capability runbook for this invocation
        capability_runbook = load_capability(capability_id)

        # Check CONFIRM BEFORE before proceeding
        confirm_tools = state["process_runbook"].get("confirm_before", [])
        tool_name = capability_runbook.get("tool", "")
        if tool_name in confirm_tools:
            return {
                "current_capability": capability_runbook,
                "current_invocation": decision,
                "pending_confirm_tool": tool_name,
                "routing": "confirm_before",
            }

        return {
            "current_capability": capability_runbook,
            "current_invocation": decision,
            "routing": "invoke_capability",
        }

    if action == "complete_step":
        return {
            "current_step_index": idx + 1,
            "routing": "execute_step",
        }

    # Default — move to next step
    return {
        "current_step_index": idx + 1,
        "routing": "execute_step",
    }


def _is_rollup_step(step: dict) -> bool:
    """Detect the roll-up step — handled by Python, not LLM."""
    title = step.get("title", "").lower()
    return "roll up" in title or "rollup" in title or "overall status" in title


def _step_complete(step: dict, state: ProcessState) -> bool:
    """
    Check if all invocations within this step are done.
    If for_each is declared, check that all resources have results.
    """
    for_each = step.get("for_each")
    if not for_each:
        return False  # single invocation — supervisor decides

    resources = state["working_state"].get(for_each, [])
    completed = [
        r for r in state["capability_results"]
        if r.get("step_index") == state["current_step_index"]
    ]
    return len(completed) >= len(resources)


def route_from_execute_step(state: ProcessState) -> str:
    return state["routing"]
