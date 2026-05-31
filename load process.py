"""
load_process.py

Loads and parses the process runbook.
Parses STEPS into a structured execution plan.
Checks which required inputs are present and which are missing.

No LLM. Pure file loading and parsing.
Routing:
  - "clarify_inputs" if required inputs are missing
  - "execute_step"   if all required inputs are present
"""

import re
from langgraph.state import ProcessState
from utils.runbook_loader import load_process
from utils.steps_parser import parse_steps


def load_process_node(state: ProcessState) -> dict:

    # Load and parse the process runbook file
    runbook = load_process(state["process_id"])

    # Parse STEPS section into structured execution plan
    steps_plan = parse_steps(runbook.get("steps_raw", ""))

    # Seed working_state with all trigger inputs
    working_state = dict(state["trigger_inputs"])

    # Check which required inputs are present
    missing = _find_missing_required_inputs(
        runbook["inputs"], state["trigger_inputs"]
    )

    routing = "clarify_inputs" if missing else "execute_step"

    return {
        "process_runbook": runbook,
        "steps_plan": steps_plan,
        "current_step_index": 0,
        "working_state": working_state,
        "capability_results": [],
        "routing": routing,
    }


def _find_missing_required_inputs(
    input_schema: list[dict], provided: dict
) -> list[str]:
    """
    Find required inputs not present in provided dict.
    Inputs with default "discover automatically" are never missing —
    the graph handles those at runtime.
    """
    missing = []
    for field in input_schema:
        name = field.get("Field", "").strip("`")
        required = field.get("Required", "no").strip().lower() == "yes"
        default = field.get("Default", "—").strip()
        is_auto_discover = "discover automatically" in default.lower()

        if required and not is_auto_discover and name not in provided:
            missing.append(name)

    return missing


def route_from_load_process(state: ProcessState) -> str:
    return state["routing"]
