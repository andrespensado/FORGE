from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore 
from langchain_core.utils.uuid import uuid7
from langgraph.types import Command, interrupt

"""
Lab C (45–60 min): checkpointer en memoria para empezar,
 thread_id, interrupt() y Command(resume=...); después 
 checkpointer SQLite para reiniciar proceso. 
 
 Los nodos interrumpidos pueden volver a ejecutarse desde
 el inicio: separar efectos laterales y hacerlos 
 idempotentes.
"""

class State:
    pregunta: str
    answer: str
    artifact_hash: str
    approved: bool

def proposal(state:State):
    return{
        "answer": "Para responder a esta pregunta necesito utilizar la calculadora."
    }

def show_result(state:State):
    return{
        "answer":"El resultado según la calculadora es 0"
    }

def aproval(state:State):
    decision = interrupt({
        "pregunta": "¿Apruebas esta decisión?",
        "hash": state["artifact_hash"],
    })

    return {"approved": decision}

builder = StateGraph(State)

builder.add_node("proposal", proposal)
builder.add_node("aproval", aproval)
builder.add_node("show_result", show_result)

builder.add_edge(START, "proposal")
builder.add_edge("proposal", "aproval")
builder.add_conditional_edges(
    "aproval",
    lambda state: "show_result" if state["approved"] else END,
)
builder.add_edge("show_result", END)

config = {"configurable": {"thread_id": "lab-c"}}
graph = builder.compile(checkpointer=InMemorySaver(), store=InMemoryStore())

datos_iniciales = {"pregunta": "Puedes calcular cuánto da la siguiente operacion? 4+2(5-7)", "artifact_hash": "hash-ficticio"}

pausa = graph.invoke(datos_iniciales, config=config)
print(pausa["__interrupt__"])

resultado = graph.invoke(Command(resume=False), config=config)
print(resultado)

