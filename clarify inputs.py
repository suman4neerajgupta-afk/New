"""
clarify_inputs.py

When required inputs are missing, this node uses an LLM to:
1. Look at what inputs the process needs
2. Look at the conversation history
3. Extract whatever the user has already provided
4. Generate one friendly question for everything still missing

This is the ONLY node that handles input resolution.
After the user replies, load_process runs again and re-checks.

One LLM call. Small context — just the INPUTS table + conversation.
"""

import json
from langgraph.state import ProcessState
from langgraph.types import interrupt
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import SystemMessage, HumanMessage


resolver_llm = ChatAnthropic(
    model="claude-haiku-4-5-20251001",
    max_tokens=500,
)

RESOLVE_PROMPT = """
You are helping resolve inputs needed to run a production process.

The process needs these inputs:
{inputs_table}

Conversation so far:
{conversation}

From the conversation, extract any input values the user has provided.
For inputs with default "discover automatically" — mark as SKIP, never ask user.
For optional inputs not mentioned — mark as SKIP.
For required inputs not found — list as MISSING.

Return JSON only:
{{
  "extracted": {{"field_name": "value"}},
  "missing": ["field_name"],
  "question": "one friendly question asking for all missing fields, or null if none missing"
}}
"""


def clarify_inputs_node(state: ProcessState) -> dict:
    """
    Extract inputs from conversation history.
    If still missing: interrupt and ask the user.
    If all resolved: merge into resolved_inputs and continue.
    """

    runbook = state["process_runbook"]
    inputs_table = _format_inputs_table(runbook["inputs"])
    conversation = _format_conversation(state.get("trigger_inputs", {}))

    response = resolver_llm.invoke([
        SystemMessage(content=RESOLVE_PROMPT.format(
            inputs_table=inputs_table,
            conversation=conversation,
        )),
        HumanMessage(content="Extract and resolve inputs now."),
    ])

    try:
        result = json.loads(response.content)
    except json.JSONDecodeError:
        result = {"extracted": {}, "missing": [], "question": None}

    extracted = result.get("extracted", {})
    missing = result.get("missing", [])
    question = result.get("question")

    # Merge newly extracted into resolved_inputs
    resolved = {**state.get("resolved_inputs", {}), **extracted}

    if missing and question:
        # Interrupt — send question to user and wait for reply
        user_reply = interrupt({"question": question})

        # User's reply comes back as a new trigger_input
        # Merge it in and re-run clarification on next graph cycle
        new_trigger_inputs = {
            **state["trigger_inputs"],
            "_user_reply": user_reply,
        }
        return {
            "trigger_inputs": new_trigger_inputs,
            "resolved_inputs": resolved,
            "routing": "load_process",  # loop back to re-check
        }

    # All resolved
    working_state = {**state.get("working_state", {}), **resolved}
    return {
        "resolved_inputs": resolved,
        "working_state": working_state,
        "routing": "execute_step",
    }


def _format_inputs_table(inputs: list[dict]) -> str:
    lines = []
    for f in inputs:
        name = f.get("Field", "").strip("`")
        required = f.get("Required", "no")
        default = f.get("Default", "—")
        description = f.get("Description", "")
        lines.append(f"- {name} (required: {required}, default: {default}): {description}")
    return "\n".join(lines)


def _format_conversation(trigger_inputs: dict) -> str:
    reply = trigger_inputs.get("_user_reply", "")
    original = trigger_inputs.get("original_message", "")
    parts = []
    if original:
        parts.append(f"User: {original}")
    if reply:
        parts.append(f"User follow-up: {reply}")
    return "\n".join(parts) if parts else "No conversation yet."


def route_from_clarify(state: ProcessState) -> str:
    return state["routing"]
