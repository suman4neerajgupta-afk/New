"""
invoke_capability.py

Worker node. Executes one capability invocation with minimal context.

The LLM receives ONLY:
- The capability file (WHAT TO CHECK section + OUTPUT section)
- The inputs for this one resource

Nothing else. No process file. No other capability outputs.
This is what keeps capability worker context small.

After execution, writes OUTPUT fields into working_state
so subsequent capabilities can read them by field name.
This is how inter-capability data flow works at runtime.
"""

import json
from langgraph.state import ProcessState, CapabilityResult
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import SystemMessage, HumanMessage
from utils.runbook_loader import load_capability


worker_llm = ChatAnthropic(
    model="claude-sonnet-4-20250514",
    max_tokens=800,
)

WORKER_PROMPT = """
You are executing a single capability check for one specific resource.

Your job:
1. Read WHAT TO CHECK — understand what to look for and the threshold rules
2. Call the specified MCP tool with the provided inputs
3. Apply the threshold rules to the raw tool output
4. Return ONLY the OUTPUT fields defined in the capability

Rules:
- Apply [bracketed] thresholds exactly as written — they are precise values
- For context-dependent rules (e.g. "but first check deployment") — make
  that check before deciding severity
- Status values always UPPERCASE: HEALTHY, DEGRADED, CRITICAL, UNREACHABLE
- Return every OUTPUT field — use null if a value is not available
- Return JSON only, no preamble
"""


def invoke_capability_node(state: ProcessState) -> dict:
    """
    Execute one capability invocation.

    Works for both:
    A) Process step invocation — capability_id from current_invocation
    B) Direct capability call — capability_id from state["capability_id"]
    """

    is_direct = state["is_direct_capability"]

    if is_direct:
        # Direct call — load capability from state
        capability_id = state["capability_id"]
        capability_runbook = load_capability(capability_id)
        resource_id = "direct"
        inputs = dict(state["trigger_inputs"])
    else:
        # Process step call — use current_invocation from execute_step
        invocation = state["current_invocation"]
        capability_id = invocation["capability_id"]
        capability_runbook = state["current_capability"]
        resource_id = invocation.get("resource_id", "unknown")

        # Resolve inputs from working_state
        # This is inter-capability data flow:
        # prior capability outputs are in working_state
        # invocation.passing tells us which keys to forward
        inputs = _resolve_inputs(invocation, state["working_state"])

    # Build minimal context for worker LLM
    # Only the relevant sections of the capability file + inputs
    context = _build_worker_context(capability_runbook, inputs, resource_id)

    response = worker_llm.invoke([
        SystemMessage(content=WORKER_PROMPT),
        HumanMessage(content=context),
    ])

    try:
        output = json.loads(response.content)
    except json.JSONDecodeError:
        output = {
            "status": "UNREACHABLE",
            "error": f"Failed to parse capability output",
        }

    status = output.get("status", "UNREACHABLE")

    # Build audit result
    result: CapabilityResult = {
        "capability_id": capability_id,
        "resource_id": resource_id,
        "status": status,
        "output": output,
        "step_index": state.get("current_step_index", 0),
    }

    if is_direct:
        # Direct call — output is the final answer
        return {
            "capability_results": [result],
            "output_metadata": output,
            "overall_status": status,
            "routing": "output",
        }

    # Process call — write outputs into working_state
    # so subsequent steps can read them by field name
    updated_ws = dict(state["working_state"])

    collect_as = state["current_invocation"].get("collect_as")
    if collect_as:
        # Loop result — append to list in working_state
        existing = updated_ws.get(collect_as, [])
        updated_ws[collect_as] = existing + [output]
    else:
        # Single result — merge all output fields directly
        updated_ws.update(output)

    return {
        "capability_results": [result],
        "working_state": updated_ws,
        "routing": "execute_step",  # go back to supervisor for next invocation
    }


def _resolve_inputs(invocation: dict, working_state: dict) -> dict:
    """
    Resolve capability inputs from working_state.

    working_state contains:
    - All trigger inputs
    - All prior capability OUTPUT fields

    invocation.passing lists which keys to forward to this capability.
    This is how inter-capability data flow works — prior outputs
    become inputs to the next capability naturally.
    """
    resolved = {}

    # Always pass environment
    if "environment" in working_state:
        resolved["environment"] = working_state["environment"]

    # Pass keys declared in the invocation plan
    for key in invocation.get("passing", []):
        if key in working_state:
            resolved[key] = working_state[key]

    # Pass the specific resource for this invocation
    resource_id = invocation.get("resource_id")
    if resource_id and resource_id != "_single":
        resource_key = _infer_resource_key(invocation["capability_id"])
        resolved[resource_key] = resource_id

    return resolved


def _infer_resource_key(capability_id: str) -> str:
    """
    Map capability id to its primary resource input key.
    Read from capability INPUTS table in production.
    """
    mapping = {
        "check-microservice-health": "service_name",
        "check-database-health": "db_instance_id",
        "check-polypaths-health": "polypaths_cluster",
        "get-active-alerts": "resource_id",
        "post-report": "findings",
        "send-notification": "summary",
    }
    return mapping.get(capability_id, "resource_id")


def _build_worker_context(
    runbook: dict, inputs: dict, resource_id: str
) -> str:
    """
    Minimal context for the worker LLM.
    Only WHAT TO CHECK and OUTPUT sections from the capability file.
    Plus inputs for this one resource.
    """
    what_to_check = runbook.get("what_to_check_raw", "")
    output_section = runbook.get("sections", {}).get("OUTPUT", "")

    return f"""
Resource: {resource_id}

=== WHAT TO CHECK ===
{what_to_check}

=== OUTPUT FIELDS TO RETURN ===
{output_section}

=== YOUR INPUTS FOR THIS INVOCATION ===
{json.dumps(inputs, indent=2)}

Call the tool, apply the rules, return the OUTPUT fields as JSON.
"""


def route_from_invoke_capability(state: ProcessState) -> str:
    return state["routing"]
