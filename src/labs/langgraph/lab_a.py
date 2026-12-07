from langgraph.graph import StateGraph, START, END

class State:
    name: str
    description: str

def increment_state(state: State) -> State:
    return {
        "name": state["name"] + "_next",
        "description": state["description"] + " (incremented)"
    }

builder = StateGraph(State)

builder.add_node("increment_state", increment_state)
builder.add_edge(START, "increment_state")
builder.add_edge("increment_state", END)

graph = builder.compile()
print(graph.invoke({"name": "FORGE", "description": "A simple state graph example"}))
