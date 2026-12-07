# FORGE

**Spanish version:** [README_es.md](README_es.md).

FORGE is a local project for building reusable Python tools through a controlled process of generation, independent validation, human approval, and isolated execution. The goal is for an agent to retrieve an approved tool in a later session without generating it again.

**Current status:** work in progress. The CLI runs a deterministic LangGraph demo; it does not yet generate tools with an LLM or execute tool code in Docker. The architecture, scope, and acceptance criteria are documented in [FORGE.md](FORGE.md) (in Spanish).

## Implemented so far

- A LangGraph demo with success and rejection paths, without an LLM or Docker, plus introductory exercises in `src/labs/langgraph/`.
- Pydantic contracts for proposals, tool versions, validation reports, approvals, and execution results.
- A SQLite registry with transactions, versions, dependencies per version, and reports and approvals linked to a specific version.
- Hash calculation and verification, registry queries, and an executability check based on approval and integrity.
- Automated tests for the CLI, contracts, and registry.

## Run the project

You need Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync --group dev
uv run python -m forge.cli demo aggregate_net_by_currency
uv run python -m forge.cli demo aggregate_net_by_currency --reject
uv run python -m pytest
```

The two CLI commands take the success and rejection paths of a small demo and return JSON. The `forge demo ...` command is also available on systems that allow installed command scripts to run directly.

## Remaining work

| Ticket | What remains |
|---|---|
| **FOR-002 — Registry** | Finish `register_version()` so it creates a new version without changing the previous one, assigns its version number and parent, and resets validation and approval data. Add tests for that flow. |
| **FOR-003 — Sandbox** | Build the runner and Docker supervisor, pin the image, and verify isolation, resource limits, timeouts, and cleanup. The current `Dockerfile` and `runner.py` are only starting points. |
| **FOR-004 — Validation** | Add static analysis, dependency policy, independent functional tests, and complete validation reports. |
| **FOR-005 — LLM** | Integrate the planner and generator with structured output and limits on calls and model usage. |
| **FOR-006 — LangGraph and approval** | Connect the services in the real graph, limit repair attempts, and support pause and resume for human approval. |
| **FOR-007 — Procedural memory** | Retrieve each tool's context and demonstrate reuse of an approved version across sessions. |
| **FOR-008 — Evaluation** | Compare generation and reuse with reproducible tasks and metrics. This is an extension after the functional MVP. |

Each ticket, its acceptance criteria, and the distinction between MVP requirements and future extensions are described in [FORGE.md](FORGE.md). Semantic search and advanced memory belong to the later Cortex extension.

## Project layout

| Path | Contents |
|---|---|
| `src/forge/schemas/` | Data contracts. |
| `src/forge/registry/` | SQLite persistence, service, and integrity checks. |
| `src/forge/agent/` | State and future graph integration. |
| `src/forge/validation.py` | Checks performed before registration. |
| `src/sandbox/` | Starting point for the isolated runner. |
| `tests/` | Automated tests. |

## Music for the project

If you would like to see what I am listening to while working on FORGE, I keep a log in [PLAYLIST.md](PLAYLIST.md).
