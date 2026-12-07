"""Lab B: conditional routes, bounded retries, and a graph safety limit."""

from typing import TypedDict

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

MAX_ATTEMPTS = 2


class State(TypedDict):
    question: str
    answer: str
    attempts: int
    failures_before_success: int  # Simulation only: no real MCP call.
    succeeded: bool


"""
Esta función nos permite definir
un nodo inicial, para poder luego
incluir un edge condicional sobre 
el valor de question en State
"""
def classify(state: State) -> dict:
    # Keep this node to show where the first routing decision happens.
    return {}


def mcp_tool_call(state: State) -> dict:
    attempt = state["attempts"] + 1
    succeeded = attempt > state["failures_before_success"]
    return {
        "attempts": attempt,
        "succeeded": succeeded,
        "answer": "La llamada simulada salió bien." if succeeded else "La llamada simulada falló.",
    }


def memory_retrieval(state: State) -> dict:
    return {"answer": "Puedo responder esta pregunta con la memoria actual."}


def exhausted(state: State) -> dict:
    return {"answer": f"Fallo controlado: agotados {state['attempts']} intentos."}


"""
Función de enrutado, que devuelve 
un valor A o B en base al nombre 
del nodo al que tenga que ir.
"""
def routing_function(state: State) -> str:
    return "mcp_tool_call" if "mcp" in state["question"].lower() else "memory_retrieval"


def route_after_call(state: State) -> str:
    if state["succeeded"]:
        return "success"
    if state["attempts"] < MAX_ATTEMPTS:
        return "retry"
    return "exhausted"


builder = StateGraph(State)
builder.add_node("classify", classify)
builder.add_node("mcp_tool_call", mcp_tool_call)
builder.add_node("memory_retrieval", memory_retrieval)
builder.add_node("exhausted", exhausted)

builder.add_edge(START, "classify")
builder.add_conditional_edges("classify", routing_function)
builder.add_conditional_edges(
    "mcp_tool_call",
    route_after_call,
    {"success": END, "retry": "mcp_tool_call", "exhausted": "exhausted"},
)
builder.add_edge("memory_retrieval", END)
builder.add_edge("exhausted", END)

graph = builder.compile()


def initial_state(question: str, failures_before_success: int) -> State:
    return {
        "question": question,
        "answer": "",
        "attempts": 0,
        "failures_before_success": failures_before_success,
        "succeeded": False,
    }


if __name__ == "__main__":
    # This limit counts graph steps, not MCP attempts. The state counter is
    # what makes the normal retry path finish without an exception.
    config = {"recursion_limit": 10}
    for label, question, failures in [
        ("Memoria", "Responde con tu memoria", 0),
        ("Éxito inmediato", "Usa MCP", 0),
        ("Éxito tras reintento", "Usa MCP", 1),
        ("Intentos agotados", "Usa MCP", 2),
    ]:
        print(label, graph.invoke(initial_state(question, failures), config=config))

    # Deliberately too low: illustrates the independent LangGraph safeguard.
    try:
        graph.invoke(initial_state("Usa MCP", 2), config={"recursion_limit": 1})
    except GraphRecursionError:
        print("Límite de pasos del grafo alcanzado (demostración).")
