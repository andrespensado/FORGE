# FORGE

**Spanish version:** [README_es.md](README_es.md).

FORGE is a local harness for building reusable Python tools through controlled generation, independent validation, human approval, and isolated execution. The goal is for an agent to retrieve an approved tool in a later session without generating it again. The MVP uses E2B for isolated execution behind a provider independent sandbox contract; a self managed Docker provider is a future extension.

**Current status:** FOR-001 and FOR-002 are complete. The CLI runs a deterministic LangGraph demo, and the versioned SQLite registry and data contracts are in place. The E2B sandbox integration, LLM tool generation, and end to end workflow are still in development. Architecture, scope, and acceptance criteria are documented in [FORGE.md](FORGE.md) (in Spanish).

## Implemented so far

- A LangGraph demo with success and rejection paths, without an LLM or live sandbox, plus introductory exercises in `src/labs/langgraph/`.
- Pydantic contracts for proposals, tool versions, validation reports, approvals, execution requests, and execution results.
- A SQLite registry with transactions, immutable tool versions, dependencies per version, reports and approvals linked to a specific version, and separate execution request and result records.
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
| **FOR-003 — Sandbox** | Complete the E2B backend and Forge's execution supervisor behind a provider independent contract; verify direct dependency policy, isolation, network restrictions, timeouts, cancellation, and cleanup. Docker is a future provider option. |
| **FOR-004 — Validation** | Add static analysis, dependency policy, independent functional tests, complete validation reports, and concurrent execution with a separate provider instance per run. |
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
| `src/forge/sandbox/` | E2B backend, execution supervisor, and sandbox runtime under development. |
| `src/sandbox/` | Early Docker scaffold, reserved for a future local provider. |
| `tests/` | Automated tests. |

## Music for the project

If you would like to see what I am listening to while working on FORGE, I keep a log in [PLAYLIST.md](PLAYLIST.md).
