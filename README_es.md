# FORGE

**Versión en inglés:** [README.md](README.md).

FORGE es un harness local para crear herramientas Python reutilizables mediante generación controlada, validación independiente, aprobación humana y ejecución aislada. El objetivo es que un agente pueda recuperar una herramienta aprobada en una sesión posterior sin volver a generarla. El MVP utilizará E2B para la ejecución aislada mediante un contrato independiente del proveedor; Docker queda como futura alternativa autogestionada.

**Estado actual:** FOR-001 y FOR-002 están terminados. FOR-003 ya dispone de proveedor E2B y supervisor de ejecución implementados, con pruebas locales y pruebas remotas opcionales; quedan pendientes comprobaciones de identidad del entorno y auditoría. La CLI todavía solo ejecuta una demostración determinista de LangGraph. La validación independiente (FOR-004), la generación con LLM y el flujo completo aún no están integrados. La arquitectura, el alcance y los criterios de aceptación están en [FORGE.md](FORGE.md).

## Qué hay implementado

- Demostración de LangGraph con rutas de éxito y rechazo, sin LLM ni sandbox real, y ejercicios introductorios en `src/labs/langgraph/`.
- Contratos Pydantic para propuestas, versiones de herramientas, informes, aprobaciones, peticiones y resultados de ejecución.
- Registro SQLite con transacciones, versiones inmutables de herramientas, dependencias por versión, informes y aprobaciones vinculados a una versión concreta, y registros separados de petición y resultado de ejecución.
- Cálculo y comprobación de resúmenes criptográficos, consultas del registro y comprobación de ejecutabilidad basada en aprobación e integridad.
- Supervisor de ejecución independiente del proveedor que comprueba las peticiones contra el registro, aplica límites de política y concurrencia, normaliza resultados y registra peticiones y resultados por separado.
- Proveedor E2B que crea un sandbox nuevo por ejecución, instala las dependencias directas autorizadas antes de cargar el código, comprueba el bloqueo de la red saliente antes de ejecutarlo y admite tiempos de espera, cancelación, salida acotada y limpieza.
- Pruebas automatizadas para la CLI, los contratos, el registro, el supervisor y el proveedor, además de pruebas de integración E2B opcionales.

## Probar el proyecto

Se necesitan Python 3.12 o posterior y [uv](https://docs.astral.sh/uv/).

```powershell
uv sync --group dev
uv run python -m forge.cli demo aggregate_net_by_currency
uv run python -m forge.cli demo aggregate_net_by_currency --reject
uv run python -m pytest
```

Las dos llamadas a la CLI recorren las ramas de una pequeña demostración y devuelven JSON. También existe el comando `forge demo ...` cuando el sistema permite ejecutar directamente los comandos instalados. La ejecución normal de las pruebas omite las seis pruebas remotas de E2B; estas requieren `FORGE_RUN_E2B_TESTS=1` y `E2B_API_KEY`.

## Qué falta

| Ticket | Trabajo pendiente |
|---|---|
| **FOR-003 — Sandbox** | Completar las comprobaciones de identidad del entorno y auditoría del proveedor E2B y del supervisor ya implementados. El cierre coordinado de la CLI queda para cuando esta ejecute herramientas. Docker sigue siendo una opción futura. |
| **FOR-004 — Validación** | Añadir análisis estático, contraste de imports con dependencias, pruebas funcionales independientes, informes completos y ejecuciones simultáneas con una instancia de proveedor por solicitud. |
| **FOR-005 — LLM** | Integrar el planificador y el generador con salida estructurada y límites de llamadas y de consumo del modelo. |
| **FOR-006 — LangGraph y aprobación** | Conectar los servicios en el grafo real, controlar los intentos de reparación y permitir pausa y reanudación para aprobación humana. |
| **FOR-007 — Memoria procedimental** | Recuperar el contexto de cada herramienta y demostrar la reutilización de una versión aprobada entre sesiones. |
| **FOR-008 — Evaluación** | Comparar generación y reutilización con tareas y métricas reproducibles. Es una ampliación posterior al MVP funcional. |

El detalle de cada ticket y la separación entre requisitos del MVP y ampliaciones futuras están en [FORGE.md](FORGE.md). La búsqueda semántica y la memoria avanzada pertenecen a la ampliación Cortex.

## Estructura

| Ruta | Contenido |
|---|---|
| `src/forge/schemas/` | Contratos de datos. |
| `src/forge/registry/` | Persistencia SQLite, repositorio e integridad. |
| `src/forge/agent/` | Estado y futura integración del grafo. |
| `src/forge/validation.py` | Comprobaciones previas al registro. |
| `src/forge/sandbox/` | Proveedor E2B, contrato del proveedor, configuración y runtime del sandbox. |
| `src/forge/services/` | Servicio del registro y supervisor de ejecución. |
| `tests/` | Pruebas automatizadas. |

## Música del proyecto

Si quieres consultar la lista de música que escucho mientras trabajo en FORGE, la voy anotando en [PLAYLIST_es.md](PLAYLIST_es.md).
