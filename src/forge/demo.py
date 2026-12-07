"""Deterministic graph used only to demonstrate the FOR-001 CLI."""

from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph


class DemoState(TypedDict):
    proposal: str
    simulated_check_passes: bool
    outcome: str


def prepare(state: DemoState) -> dict[str, str]:
    return {"proposal": state["proposal"].strip()}


def route(state: DemoState) -> Literal["passed", "rejected"]:
    return "passed" if state["simulated_check_passes"] else "rejected"


def passed(state: DemoState) -> dict[str, str]:
    return {"outcome": f"Demo check passed for {state['proposal']}"}


def rejected(state: DemoState) -> dict[str, str]:
    return {"outcome": f"Demo check rejected {state['proposal']}"}


def build_demo_graph():
    builder = StateGraph(DemoState)
    builder.add_node("prepare", prepare)
    builder.add_node("passed", passed)
    builder.add_node("rejected", rejected)
    builder.add_edge(START, "prepare")
    builder.add_conditional_edges("prepare", route)
    builder.add_edge("passed", END)
    builder.add_edge("rejected", END)
    return builder.compile()
