# FORGE

**Spanish version:** [README_es.md](README_es.md).

FORGE is a local harness for building reusable Python tools through controlled generation, independent validation, human approval, and isolated execution. The goal is for an agent to retrieve an approved tool in a later session without generating it again. The MVP uses E2B for isolated execution behind a provider independent sandbox contract; a self managed Docker provider is a future extension.

**Current status:** FOR-001 and FOR-002 are complete. FOR-003 has an implemented E2B provider and execution supervisor, with local and opt-in remote tests; environment identity and audit checks remain open. The CLI still runs only a deterministic LangGraph demo. Independent validation (FOR-004), LLM tool generation, and the end to end workflow are not yet integrated. Architecture, scope, and acceptance criteria are documented in [FORGE.md](FORGE.md) (in Spanish).

## Implemented so far

- A LangGraph demo with success and rejection paths, without an LLM or live sandbox, plus introductory exercises in `src/labs/langgraph/`.
- Pydantic contracts for proposals, tool versions, validation reports, approvals, execution requests, and execution results.
- A SQLite registry with transactions, immutable tool versions, dependencies per version, reports and approvals linked to a specific version, and separate execution request and result records.
- Hash calculation and verification, registry queries, and an executability check based on approval and integrity.
- A provider independent execution supervisor that checks requests against the registry, applies policy and concurrency limits, normalizes results, and records requests and results separately.
- An E2B provider that creates a fresh sandbox per execution, installs allowed direct dependencies before uploading tool code, checks that outbound network access is disabled before running it, and supports timeouts, cancellation, bounded output, and cleanup.
- Automated tests for the CLI, contracts, registry, supervisor, and sandbox provider, plus opt-in E2B integration tests.

## Run the project

You need Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync --group dev
uv run python -m forge.cli demo aggregate_net_by_currency
uv run python -m forge.cli demo aggregate_net_by_currency --reject
uv run python -m pytest
```

The two CLI commands take the success and rejection paths of a small demo and return JSON. The `forge demo ...` command is also available on systems that allow installed command scripts to run directly. The default test run skips the six remote E2B tests; they require `FORGE_RUN_E2B_TESTS=1` and `E2B_API_KEY`.

## Remaining work

| Ticket | What remains |
|---|---|
| **FOR-003 — Sandbox** | Finish environment identity and audit checks for the implemented E2B provider and supervisor. Coordinated CLI shutdown remains for when the CLI executes tools. Docker is a future provider option. |
| **FOR-004 — Validation** | Add static analysis, import-to-dependency checks, independent functional tests, complete validation reports, and concurrent execution with a separate provider instance per run. |
| **FOR-005 — LLM** | Integrate the planner and generator with structured output and limits on calls and model usage. |
| **FOR-006 — LangGraph and approval** | Connect the services in the real graph, limit repair attempts, and support pause and resume for human approval. |
| **FOR-007 — Procedural memory** | Retrieve each tool's context and demonstrate reuse of an approved version across sessions. |
| **FOR-008 — Evaluation** | Compare generation and reuse with reproducible tasks and metrics. This is an extension after the functional MVP. |

Each ticket, its acceptance criteria, and the distinction between MVP requirements and future extensions are described in [FORGE.md](FORGE.md). Semantic search and advanced memory belong to the later Cortex extension.

## Project layout

| Path | Contents |
|---|---|
| `src/forge/schemas/` | Data contracts. |
| `src/forge/registry/` | SQLite persistence, repository, and integrity checks. |
| `src/forge/agent/` | State and future graph integration. |
| `src/forge/validation.py` | Checks performed before registration. |
| `src/forge/sandbox/` | E2B provider, provider contract, configuration, and sandbox runtime. |
| `src/forge/services/` | Registry service and execution supervisor. |
| `tests/` | Automated tests. |

## Music for the project

If you would like to see what I am listening to while working on FORGE, I keep a log in [PLAYLIST.md](PLAYLIST.md).
