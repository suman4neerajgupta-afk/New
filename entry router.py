"""
entry_router.py

First node in the graph. Decides which path to take:
- Direct capability call → skip process loading, go straight to invoke_capability
- Process run → go to load_process

No LLM. Pure routing based on state fields.
"""

from langgraph.state import ProcessState


def entry_router_node(state: ProcessState) -> dict:
    if state["is_direct_capability"]:
        return {"routing": "invoke_capability"}
    return {"routing": "load_process"}


def route_from_entry(state: ProcessState) -> str:
    return state["routing"]
