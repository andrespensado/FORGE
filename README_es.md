# FORGE

**Versión en inglés:** [README.md](README.md).

FORGE es un proyecto local para crear herramientas Python reutilizables con un proceso controlado de generación, validación independiente, aprobación humana y ejecución aislada. El objetivo es que un agente pueda recuperar una herramienta aprobada en una sesión posterior sin volver a generarla.

**Estado actual:** prototipo en desarrollo. La CLI ejecuta una demostración determinista de LangGraph; todavía no genera herramientas con un LLM ni ejecuta código de herramientas en Docker. La arquitectura, el alcance y los criterios de aceptación están en [FORGE.md](FORGE.md).

## Qué hay implementado

- Demostración de LangGraph con rutas de éxito y rechazo, sin LLM ni Docker, y ejercicios introductorios en `src/labs/langgraph/`.
- Contratos Pydantic para propuestas, versiones de herramientas, informes, aprobaciones y resultados de ejecución.
- Registro SQLite con transacciones, versiones, dependencias por versión, informes y aprobaciones vinculados a una versión concreta.
- Cálculo y comprobación de resúmenes criptográficos, consultas del registro y comprobación de ejecutabilidad basada en aprobación e integridad.
- Pruebas automatizadas para la CLI, los contratos y el registro.

## Probar el proyecto

Se necesitan Python 3.12 o posterior y [uv](https://docs.astral.sh/uv/).

```powershell
uv sync --group dev
uv run python -m forge.cli demo aggregate_net_by_currency
uv run python -m forge.cli demo aggregate_net_by_currency --reject
uv run python -m pytest
```

Las dos llamadas a la CLI recorren las ramas de una pequeña demostración y devuelven JSON. También existe el comando `forge demo ...` cuando el sistema permite ejecutar directamente los comandos instalados.

## Qué falta

| Ticket | Trabajo pendiente |
|---|---|
| **FOR-002 — Registro** | Terminar `register_version()` para crear una versión nueva sin modificar la anterior, asignar número y versión padre, y reiniciar los datos de validación y aprobación. Completar las pruebas de ese flujo. |
| **FOR-003 — Sandbox** | Construir el ejecutor y el supervisor Docker, fijar la imagen y comprobar aislamiento, límites, tiempos de espera y limpieza. El `Dockerfile` y `runner.py` actuales son solo puntos de partida. |
| **FOR-004 — Validación** | Añadir análisis estático, política de dependencias, pruebas funcionales independientes y generación de informes completos. |
| **FOR-005 — LLM** | Integrar el planificador y el generador con salida estructurada y límites de llamadas y de consumo del modelo. |
| **FOR-006 — LangGraph y aprobación** | Conectar los servicios en el grafo real, controlar los intentos de reparación y permitir pausa y reanudación para aprobación humana. |
| **FOR-007 — Memoria procedimental** | Recuperar el contexto de cada herramienta y demostrar la reutilización de una versión aprobada entre sesiones. |
| **FOR-008 — Evaluación** | Comparar generación y reutilización con tareas y métricas reproducibles. Es una ampliación posterior al MVP funcional. |

El detalle de cada ticket y la separación entre requisitos del MVP y ampliaciones futuras están en [FORGE.md](FORGE.md). La búsqueda semántica y la memoria avanzada pertenecen a la ampliación Cortex.

## Estructura

| Ruta | Contenido |
|---|---|
| `src/forge/schemas/` | Contratos de datos. |
| `src/forge/registry/` | Persistencia SQLite, servicio e integridad. |
| `src/forge/agent/` | Estado y futura integración del grafo. |
| `src/forge/validation.py` | Comprobaciones previas al registro. |
| `src/sandbox/` | Base del futuro ejecutor aislado. |
| `tests/` | Pruebas automatizadas. |

## Música del proyecto

Si quieres consultar la lista de música que escucho mientras trabajo en FORGE, la voy anotando en [PLAYLIST_es.md](PLAYLIST_es.md).
