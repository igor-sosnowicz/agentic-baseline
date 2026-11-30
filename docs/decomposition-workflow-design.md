# Decomposition Workflow Design

**Status:** Design only — no implementation code.
**Repository:** `/home/igor/agentic-baseline`
**Owner:** Senior software architecture

This document designs the LangGraph multi-agent workflows that implement high-level and low-level task decomposition for argument analysis. It conforms to the existing codebase structure, naming conventions, and configuration schema.

---

## 1. Existing artifacts relied upon

The design below references the following existing files and symbols. New workflow code must reuse these rather than duplicate them.

| Artifact | Path | Key symbols |
|---|---|---|
| Agent builder | `src/agentic_baseline/agents.py` | `build_agent(agent_config) -> CompiledStateGraph`, `load_agent_config(config_filename)`, `create_agent(model=, tools=, state_schema=, system_prompt=, response_format=)` |
| Workflow state | `src/agentic_baseline/workflow/state.py` | `AgentState` TypedDict with `Annotated[list, operator.add]` fields |
| Config schema | `src/agentic_baseline/config/schemas.py` | `ExperimentConfig`, `ExperimentsConfig`, `DecompositionLevel`, `DelegationMode`, `ExecutionMode` |
| Config loader | `src/agentic_baseline/config/loader.py` | `load_config()`, `get_experiment(experiment_name)` |
| Experiments YAML | `src/agentic_baseline/config/experiments.yaml` | `baseline`, `high_level`, `low_level` experiment definitions |
| Reporting schemas | `src/agentic_baseline/reporting/schemas.py` | `Report`, `ReportArgument`, `ArgumentRelation`, `ReportFinding`, `ReportSource`, `RelationType` |
| Reporting storage | `src/agentic_baseline/reporting/storage.py` | `save_report(report: Report) -> dict[str, str]` |
| Report tool | `src/agentic_baseline/tools/report.py` | `save_report` LangChain tool (validates + stores) |
| Tool registry | `src/agentic_baseline/tools/api.py` | `find_websites`, `access_website`, `search_documents`, `read_document`, `save_report` |
| Data types | `src/agentic_baseline/data_types.py` | `AgentConfig`, `InterpretativeFrame`, `ArgumentAnalysis`, `ArgumentAnalysisResult` |
| Agent states | `src/agentic_baseline/agent_states.py` | `GeneralAgentState`, `ResearcherAgentState` (subclasses of `langchain.agents.AgentState`) |
| Monitoring callbacks | `src/agentic_baseline/monitoring/callbacks.py` | `ExperimentCallbackHandler` (tracks metrics per `agent_id`) |
| Run context | `src/agentic_baseline/monitoring/context.py` | `RunContext` |
| Event logger | `src/agentic_baseline/monitoring/events.py` | `EventLogger` |
| Experiment runner | `src/agentic_baseline/experiments/runner.py` | `run_baseline(task, instance_id)` — reference pattern for context, callbacks, metrics, result serialization |

**Agent state fields** (`src/agentic_baseline/workflow/state.py`, `AgentState`, `total=False`):

- `run_id: str`, `experiment_name: str`, `task: str` — workflow metadata
- `found_documents: Annotated[list[dict[str, Any]], operator.add]` — researcher output
- `research_results: Annotated[list[dict[str, Any]], operator.add]` — researcher output
- `analysis_results: Annotated[list[dict[str, Any]], operator.add]` — analysis output
- `claims: Annotated[list[dict[str, Any]], operator.add]` — low-level decomposition output
- `evidence: Annotated[list[dict[str, Any]], operator.add]` — low-level decomposition output
- `argument_candidates: Annotated[list[dict[str, Any]], operator.add]` — low-level decomposition output
- `argument_pairs: Annotated[list[dict[str, Any]], operator.add]` — low-level decomposition output
- `final_report: dict[str, Any]`, `report_answer: str` — final outputs
- `errors: Annotated[list[str], operator.add]` — error log
- `status: str` — workflow status

All list fields use `operator.add` as the reducer, so concurrent node writes append rather than overwrite. Scalar/dict fields (`final_report`, `report_answer`, `status`) are overwritten by the last writer.

**Experiment configuration** (`src/agentic_baseline/config/experiments.yaml`):

```yaml
active_experiment: baseline

experiments:
  baseline:
    decomposition: none
    delegation: disabled
    execution: parallel
    agents: [general_purpose]
    subagents: {}

  high_level:
    decomposition: high
    delegation: disabled
    execution: parallel
    agents: [argument_finder, argument_analyst, finaliser]
    subagents: {}

  low_level:
    decomposition: low
    delegation: explicit
    execution: parallel
    agents: [argument_finder, argument_analyst, finaliser]
    subagents:
      argument_finder: [claim_finder, evidence_matcher, argument_combiner]
      argument_analyst: [stylist, framer]
      finaliser: [stylist, deduplicator]
```

The schema in `src/agentic_baseline/config/schemas.py` enforces:
- `NONE` → delegation `DISABLED`, agents `["general_purpose"]`, no subagents.
- `HIGH` → delegation `DISABLED`, no subagents.
- `LOW` → delegation `EXPLICIT`, subagents required.

---

## 2. Goals and non-goals

### Goals

1. Define two LangGraph workflows (high-level and low-level) that implement argument--counterargument analysis through task decomposition.
2. Reuse `create_agent(...)` from `src/agentic_baseline/agents.py` for every agent and subagent, preserving the existing `AgentConfig` / `build_agent` mechanism.
3. Reuse the shared `AgentState` from `src/agentic_baseline/workflow/state.py` as the single state schema across the whole graph.
4. Map decomposition levels in `src/agentic_baseline/config/experiments.yaml` directly to graph structure (no hardcoded agent lists).
5. Accumulate parallel subagent results through `operator.add` reducer fields.
6. Produce a structured `Report` (arguments + counterargument relations, styles, frames) and persist it via the `save_report` tool / `reporting/storage.py`.
7. Record failures in `state.errors` and degrade gracefully instead of crashing the whole run.

### Non-goals (explicitly out of scope for this design)

- Implementing the workflow code.
- Changing `AgentState`, `Report`, or existing agent configs.
- Subagents delegating to their own subagents (delegation depth is capped at 1).
- Replacing `create_agent` with raw `StateGraph` construction; agents remain `CompiledStateGraph` instances produced by `build_agent`.

---

## 3. High-level workflow design

### 3.1 Experiment mapping

The `high_level` experiment in `src/agentic_baseline/config/experiments.yaml`:

- `decomposition: high`, `delegation: disabled`, `execution: parallel`
- Agents: `argument_finder` → `argument_analyst` → `finaliser`
- Subagents: none

### 3.2 Graph topology

The workflow is a **linear sequential pipeline** of three top-level agent nodes:

```
argument_finder → argument_analyst → finaliser → END
```

**Why sequential at the node level despite `execution: parallel`:** each downstream node requires data produced by its upstream neighbour (`argument_analyst` needs `argument_candidates`/`claims`/`evidence` from `argument_finder`; `finaliser` needs `analysis_results` from `argument_analyst`). The `execution: parallel` setting therefore applies **inside** a node (parallel independent tool calls within one agent invocation) rather than across the three top-level nodes.

### 3.3 Mermaid view

```mermaid
graph LR
    START([START])
    AF[argument_finder]
    AA[argument_analyst]
    FIN[finaliser]
    END([END])

    START --> AF
    AF --> AA
    AA --> FIN
    FIN --> END
```

### 3.4 Node responsibilities, state reads, and state writes

| Node | Reads from state | Writes to state (reducer) | Produces |
|---|---|---|---|
| `argument_finder` | `task`, `found_documents` (optional, seeded by a prior researcher step) | `claims` (add), `evidence` (add), `argument_candidates` (add) | Raw claims, matched evidence, and unanalysed argument candidates drawn from source documents. |
| `argument_analyst` | `argument_candidates`, `claims`, `evidence` | `analysis_results` (add) | Per-argument analysis: rhetorical style, interpretative frame, and identified counterargument potential. |
| `finaliser` | `analysis_results`, `argument_candidates`, `argument_pairs` | `argument_pairs` (add), `final_report` (overwrite), `report_answer` (overwrite), `status` (overwrite) | Paired argument--counterargument list, final report dict, final answer string, terminal status. |

### 3.5 How results flow between nodes

1. `argument_finder` receives the user `task`. It searches local documents (`search_documents` / `read_document`) and optionally the web (`find_websites` / `access_website`), then extracts claims and matching evidence and combines them into `argument_candidates`. Each output is appended to the corresponding `Annotated[list, operator.add]` field.
2. `argument_analyst` receives the accumulated `argument_candidates` (plus `claims`/`evidence` for context). It analyses each candidate's claim, evidence, rhetorical style, and interpretative frame, and appends results to `analysis_results`.
3. `finaliser` receives `analysis_results` and `argument_candidates`. It groups each argument with its counterargument(s) to build `argument_pairs`, then renders the final report (title, summary, arguments, relations, sources) into `final_report` and a human-readable answer into `report_answer`. It sets `status` to `"completed"` (or `"degraded"` on partial failure — see §7).

### 3.6 Final argument--counterargument list production

The `finaliser` is responsible for producing the argument--counterargument lists:

- For each entry in `analysis_results`, it identifies an argument (claim + evidence + style + frame) and its counterargument(s) based on relationship type (`RelationType.COUNTERARGUES` / `CONTRADICTS`).
- Each pair is written to `argument_pairs` as a dict, e.g. `{ "argument_id": "A1", "counterargument_id": "A2", "relation": "counterargues", "explanation": "..." }`.
- The `finaliser` then assembles `final_report` as a `Report`-compatible dict:
  - `arguments`: list of `ReportArgument` dicts (id, claim, evidence, style, source_ids).
  - `relations`: list of `ArgumentRelation` dicts (source_argument_id, target_argument_id, type, explanation, confidence).
  - `sources`: list of `ReportSource` dicts (document_id).
  - `findings`: optional general findings.
- `report_answer` is set to a summary string.

### 3.7 Execution mode

- **Config value:** `execution: parallel`.
- **Interpretation for high-level:** top-level nodes run sequentially (enforced by data dependencies). Within each node, the underlying agent may issue independent tool calls in parallel (e.g. searching multiple documents simultaneously). No subagent fan-out exists because `delegation: disabled`.

---

## 4. Low-level workflow design

### 4.1 Experiment mapping

The `low_level` experiment in `src/agentic_baseline/config/experiments.yaml`:

- `decomposition: low`, `delegation: explicit`, `execution: parallel`
- Agents: `argument_finder` → `argument_analyst` → `finaliser`
- Subagents:
  - `argument_finder`: `claim_finder`, `evidence_matcher`, `argument_combiner`
  - `argument_analyst`: `stylist`, `framer`
  - `finaliser`: `stylist`, `deduplicator`

### 4.2 Graph topology

The same three top-level nodes, connected sequentially:

```
argument_finder → argument_analyst → finaliser → END
```

Inside each top-level node, the parent agent delegates work to its subagents **via tool calls**. Each subagent is itself a `CompiledStateGraph` produced by `build_agent` (see `src/agentic_baseline/agents.py`), exposed to the parent as a tool. The parent's LLM decides which subagent tool(s) to call; the graph routes each tool call to the corresponding subagent node, which executes and merges results back into the parent state.

Because `execution: parallel`, independent subagents under the same parent run **concurrently** (e.g. `claim_finder` and `evidence_matcher` can run in parallel). Subagents with data dependencies run sequentially (e.g. `argument_combiner` needs claims and evidence first).

### 4.3 Mermaid view

```mermaid
graph TB
    START([START])
    AF[argument_finder]
    AA[argument_analyst]
    FIN[finaliser]
    END([END])

    subgraph AF_sub [argument_finder delegation]
        CF[claim_finder]
        EM[evidence_matcher]
        AC[argument_combiner]
    end

    subgraph AA_sub [argument_analyst delegation]
        ST[stylist]
        FR[framer]
    end

    subgraph FIN_sub [finaliser delegation]
        ST2[stylist]
        DD[deduplicator]
    end

    START --> AF
    AF --> CF
    AF --> EM
    CF --> AC
    EM --> AC
    AF --> AA
    AA --> ST
    AA --> FR
    AA --> FIN
    FIN --> ST2
    FIN --> DD
    FIN --> END
```

### 4.4 Delegation pattern

Each top-level agent is built with `create_agent(...)` where its `tools` list includes **subagent tools** in addition to the base tools from `src/agentic_baseline/tools/api.py`. A subagent tool is a thin wrapper around a subagent graph:

- The subagent graph is built once via `build_agent(subagent_config)` and exposed as a callable tool whose name matches the subagent id (e.g. `claim_finder`, `evidence_matcher`).
- The parent agent's system prompt instructs it: "to accomplish your task, call the `<subagent>` tool with the relevant input; wait for results; then continue."
- When the parent emits a tool call, the graph executes the target subagent node. The subagent reads the fields it needs from state, does its work, and writes its results to state via `operator.add`. Control returns to the parent, which may emit further tool calls or finish.

**Delegation mapping:**

| Parent agent | Subagent tools (delegation targets) | Subagent responsibility | State written by subagent |
|---|---|---|---|
| `argument_finder` | `claim_finder` | Extract claims from documents | `claims` (add) |
| `argument_finder` | `evidence_matcher` | Match evidence to claims/documents | `evidence` (add) |
| `argument_finder` | `argument_combiner` | Combine claims + evidence into candidates | `argument_candidates` (add) |
| `argument_analyst` | `stylist` | Annotate rhetorical style of arguments | `analysis_results` (add) |
| `argument_analyst` | `framer` | Annotate interpretative frame (`InterpretativeFrame`) | `analysis_results` (add) |
| `finaliser` | `stylist` | Apply final styling to the report | `final_report` (overwrite) |
| `finaliser` | `deduplicator` | Remove duplicate / near-duplicate argument pairs | `argument_pairs` (add or overwrite of cleaned list) |

Notes:
- `claim_finder` and `evidence_matcher` both read source documents and can run in parallel. `argument_combiner` runs after both (depends on `claims` and `evidence`).
- `stylist` and `framer` under `argument_analyst` operate on the same `argument_candidates` and can run in parallel, each appending a partial analysis to `analysis_results`.
- Under `finaliser`, `deduplicator` operates on `argument_pairs`; `stylist` operates on the report draft. They can run in parallel if the stylist does not depend on deduplicated pairs; otherwise `deduplicator` precedes `stylist`.

### 4.5 How subagent results merge into parent state

All list-valued state fields use `operator.add`. When a subagent finishes, its output dict is merged into the parent state by appending to the relevant reducer field:

- `claim_finder` → `state["claims"] += [claim_dict, ...]`
- `evidence_matcher` → `state["evidence"] += [evidence_dict, ...]`
- `argument_combiner` → `state["argument_candidates"] += [candidate_dict, ...]`
- `stylist` (analyst) → `state["analysis_results"] += [{...style...}]`
- `framer` → `state["analysis_results"] += [{...frame...}]`
- `deduplicator` → replaces/cleans `state["argument_pairs"]` (deduplication is inherently a read-modify-write; design choice: it reads `argument_pairs`, removes duplicates, and writes the cleaned list back, overwriting the field rather than appending, since `operator.add` would re-append duplicates).
- `stylist` (finaliser) → writes `state["final_report"]` (overwrite) and `state["report_answer"]` (overwrite).

The parent top-level node reads the accumulated values after delegation completes. Because `operator.add` is associative and commutative for list concatenation, parallel subagent writes cannot clobber each other.

### 4.6 Recursion / loop limits to prevent infinite delegation

To prevent unbounded delegation loops:

1. **Delegation depth capped at 1:** Subagents are leaf nodes — they are built with only base tools (`search_documents`, `read_document`, `find_websites`, `access_website`), never with subagent tools. A subagent cannot delegate further.
2. **Max tool calls per parent node:** a configurable cap (e.g. `max_tool_calls=6`) on how many subagent tool calls a single top-level agent invocation may emit.
3. **LangGraph `recursion_limit`:** set on the graph config (e.g. `recursion_limit=25`) so the overall graph halts if something loops.
4. **Max graph steps:** total node executions across the run bounded (e.g. `max_steps=50`), after which the graph terminates with `status = "timeout"` and errors recorded.

---

## 5. State transitions

### 5.1 Transition table

For each node type, the table lists input state fields, output state fields, and reducer usage.

| Node type | Node | Input state fields | Output state fields | Reducer usage |
|---|---|---|---|---|
| Top-level agent | `argument_finder` | `task`, `found_documents` | `claims`, `evidence`, `argument_candidates`, `errors` | `claims`/`evidence`/`argument_candidates`/`errors` appended via `operator.add` |
| Top-level agent | `argument_analyst` | `argument_candidates`, `claims`, `evidence` | `analysis_results`, `errors` | `analysis_results`/`errors` appended via `operator.add` |
| Top-level agent | `finaliser` | `analysis_results`, `argument_candidates`, `argument_pairs` | `argument_pairs`, `final_report`, `report_answer`, `status`, `errors` | `argument_pairs`/`errors` appended; `final_report`/`report_answer`/`status` overwritten |
| Subagent | `claim_finder` | `task`, `found_documents` | `claims`, `errors` | `claims`/`errors` appended via `operator.add` |
| Subagent | `evidence_matcher` | `claims`, `found_documents` | `evidence`, `errors` | `evidence`/`errors` appended via `operator.add` |
| Subagent | `argument_combiner` | `claims`, `evidence` | `argument_candidates`, `errors` | `argument_candidates`/`errors` appended via `operator.add` |
| Subagent | `stylist` (analyst) | `argument_candidates` | `analysis_results`, `errors` | `analysis_results`/`errors` appended via `operator.add` |
| Subagent | `framer` | `argument_candidates` | `analysis_results`, `errors` | `analysis_results`/`errors` appended via `operator.add` |
| Subagent | `stylist` (finaliser) | `analysis_results`, `argument_pairs` | `final_report`, `report_answer`, `errors` | `final_report`/`report_answer` overwritten; `errors` appended |
| Subagent | `deduplicator` | `argument_pairs` | `argument_pairs`, `errors` | `argument_pairs` overwritten with deduplicated list; `errors` appended |

### 5.2 Accumulation across parallel subagent calls

Example: `argument_finder` delegates to `claim_finder` and `evidence_matcher` in parallel:

1. Both subagents start from the same state snapshot (they read `found_documents` / `task`).
2. `claim_finder` appends claims to `state.claims` via `operator.add`.
3. `evidence_matcher` appends evidence to `state.evidence` via `operator.add`.
4. Because the fields are distinct lists, there is no write-write conflict.
5. `argument_combiner` then runs (sequentially, after both), reads `state.claims` and `state.evidence` (now fully accumulated), and appends combined candidates to `state.argument_candidates`.

Example: `argument_analyst` delegates to `stylist` and `framer` in parallel:

1. Both read `state.argument_candidates`.
2. `stylist` appends `{ "argument_id": "A1", "style": "..." }` to `state.analysis_results`.
3. `framer` appends `{ "argument_id": "A1", "frame": "Economic" }` to `state.analysis_results`.
4. Both appends land in `analysis_results` via `operator.add`; order between them is nondeterministic but both are preserved. The finaliser later joins style and frame by `argument_id` when building pairs.

### 5.3 Metadata fields

`run_id`, `experiment_name`, and `task` are set once at graph entry (mirroring `src/agentic_baseline/experiments/runner.py`) and read-only thereafter. `status` starts as `"running"` and transitions to `"completed"`, `"degraded"`, or `"error"` at the end.

---

## 6. Output extraction

### 6.1 What the final state contains

At graph completion, `state` holds:

- `argument_pairs`: list of argument--counterargument pair dicts.
- `analysis_results`: list of per-argument analyses (claim, evidence, style, frame).
- `final_report`: dict shaped like `Report` (title, summary, findings, arguments, relations, sources).
- `report_answer`: human-readable summary string.
- `errors`: list of error strings (empty on success).
- `status`: `"completed"` / `"degraded"` / `"error"`.

### 6.2 Extraction flow

1. After `ainvoke` returns, the runner (analogous to `src/agentic_baseline/experiments/runner.py`) reads `state["final_report"]` and `state["report_answer"]`.
2. The `final_report` dict is validated against the `Report` Pydantic model from `src/agentic_baseline/reporting/schemas.py` (`Report.model_validate(...)`). Validation enforces:
   - at least one finding or argument,
   - unique document IDs in `sources`,
   - unique argument IDs,
   - relations reference known arguments and are not self-referential or duplicated.
3. The validated `Report` is saved by calling the `save_report` tool from `src/agentic_baseline/tools/report.py` (which delegates to `store_report` in `src/agentic_baseline/reporting/storage.py`), producing a JSON file under `data/reports/<report_id>.json` and returning `{ status, report_id, file_path }`.
4. Alternatively, the agent may be configured with `response_format=ProviderStrategy(Report)` so the `finaliser` emits a `Report`-conforming structured output directly; the runner then persists that object via the same `save_report` storage path.
5. Metrics are collected from `ExperimentCallbackHandler` (per `agent_id`) and logged via `EventLogger`, mirroring `run_baseline`.

### 6.3 Structured output contents

- `arguments`: each `ReportArgument` carries `id` (e.g. `A1`), `claim`, `evidence: list[str]`, `style`, `source_ids`.
- `relations`: each `ArgumentRelation` uses `RelationType` values (`counterargues`, `supports`, `qualifies`, `contradicts`, `related_to`) to link an argument to its counterargument(s), with `explanation` and optional `confidence`.
- The argument--counterargument lists are thus represented as arguments plus `counterargues` / `contradicts` relations between them.

---

## 7. Error handling

### 7.1 Where failures are recorded

Every node (top-level agent or subagent) wraps its execution in `try / except`. On failure:

1. The exception is caught inside the node.
2. A descriptive error string is appended to `state["errors"]` via the `operator.add` reducer (so concurrent node errors all survive).
3. `state["status"]` is updated: `"degraded"` if the node can still contribute partial output, `"error"` if it cannot.
4. Execution continues to the next node rather than propagating the exception, enabling graceful degradation.

### 7.2 Degradation behavior by node

| Failed node | Degraded behavior |
|---|---|
| `argument_finder` | `claims`, `evidence`, `argument_candidates` remain empty or partial. Downstream nodes run with whatever was accumulated. `finaliser` produces a report noting insufficient data. |
| `argument_analyst` | `analysis_results` is partial or empty. `finaliser` pairs arguments using raw `argument_candidates` without style/frame annotations. |
| `finaliser` | `final_report` / `report_answer` may be missing; `report_answer` contains a best-effort summary built from available `analysis_results` and `argument_pairs`. |
| Subagent (e.g. `claim_finder`) | That subagent's contribution is skipped; the parent continues with other subagents. E.g. if `claim_finder` fails, `evidence_matcher` still runs and `argument_combiner` works with evidence-only input. |

### 7.3 Infrastructure safeguards

- **LangGraph `recursion_limit`** bounds total graph execution steps; exceeding it terminates the run and sets `status = "error"` with an error entry.
- **Max tool calls per parent node** prevents runaway subagent delegation.
- **Delegation depth = 1** prevents subagents from spawning further subagents (no infinite delegation regress).
- **Monitoring:** `ExperimentCallbackHandler` logs `on_tool_error` / `on_llm_error` per `agent_id` (see `src/agentic_baseline/monitoring/callbacks.py`), and `EventLogger` writes `experiment_error` events (see `src/agentic_baseline/monitoring/events.py` and `runner.py` error handling).
- **Partial persistence:** even on failure, the runner saves whatever `final_report` / `report_answer` exist and writes `metrics.json` with partial metrics (mirroring `run_baseline`'s `except` block).

### 7.4 Error entry format

Errors are appended as human-readable strings to `state["errors"]`, e.g.:

```
"argument_finder.claim_finder: search_documents failed — timeout"
"finaliser: report validation failed — duplicate argument id A1"
```

Optionally each entry may carry a prefix `<node>.<subagent>` for traceability, matching the `agent_id` used by `ExperimentCallbackHandler`.

---

## 8. File layout

Proposed new files and their responsibilities. All paths are under `/home/igor/agentic-baseline`.

### 8.1 Workflow modules (new)

| File | Purpose |
|---|---|
| `src/agentic_baseline/workflow/__init__.py` | Exports `build_high_level_workflow`, `build_low_level_workflow`, `build_workflow`. |
| `src/agentic_baseline/workflow/nodes.py` | Shared node factory: functions that build a node wrapper around `build_agent(...)` for a given agent/subagent, mapping input→output state fields and wrapping execution in `try / except` for `state.errors`. |
| `src/agentic_baseline/workflow/high_level.py` | `build_high_level_workflow() -> CompiledStateGraph`: linear graph `argument_finder → argument_analyst → finaliser` with no delegation. |
| `src/agentic_baseline/workflow/low_level.py` | `build_low_level_workflow() -> CompiledStateGraph`: same three top-level nodes, each wired with its subagent tools per `config/experiments.yaml`, parallel subagent fan-out, recursion limits. |
| `src/agentic_baseline/workflow/delegation.py` | Subagent tool wrapping: converts a `CompiledStateGraph` subagent into a LangChain tool callable by the parent agent; enforces depth=1 and max-tool-call caps. |
| `src/agentic_baseline/workflow/output.py` | Output extraction: reads `final_report` / `report_answer` from final state, validates against `Report`, and persists via `save_report` tool / `reporting.storage.save_report`. |
| `src/agentic_baseline/workflow/errors.py` | Error-handling helpers: node wrapper `try / except`, error-string formatting, degradation policy, status transitions. |

### 8.2 Configuration files (new)

| File | Purpose |
|---|---|
| `agent-configs/argument-finder.yaml` | `AgentConfig` for `argument_finder` (tools, model, `agent_state`, system prompt path). |
| `agent-configs/argument-analyst.yaml` | `AgentConfig` for `argument_analyst`. |
| `agent-configs/finaliser.yaml` | `AgentConfig` for `finaliser`. |
| `agent-configs/claim-finder.yaml` | `AgentConfig` for subagent `claim_finder`. |
| `agent-configs/evidence-matcher.yaml` | `AgentConfig` for subagent `evidence_matcher`. |
| `agent-configs/argument-combiner.yaml` | `AgentConfig` for subagent `argument_combiner`. |
| `agent-configs/stylist.yaml` | `AgentConfig` for subagent `stylist` (shared by analyst and finaliser). |
| `agent-configs/framer.yaml` | `AgentConfig` for subagent `framer`. |
| `agent-configs/deduplicator.yaml` | `AgentConfig` for subagent `deduplicator`. |

Each config's `tools` list references names resolvable via `_resolve_tool_by_name` in `src/agentic_baseline/agents.py` (module `agentic_baseline.tools.api`), and `agent_state` references a class in `src/agentic_baseline/agent_states.py`. Existing convention: see `agent-configs/general-purpose.yaml`.

### 8.3 Prompt files (new)

| File | Purpose |
|---|---|
| `prompts/argument-finder.md` | System prompt for `argument_finder`. |
| `prompts/argument-analyst.md` | System prompt for `argument_analyst`. |
| `prompts/finaliser.md` | System prompt for `finaliser`. |
| `prompts/claim-finder.md` | System prompt for `claim_finder` subagent. |
| `prompts/evidence-matcher.md` | System prompt for `evidence_matcher` subagent. |
| `prompts/argument-combiner.md` | System prompt for `argument_combiner` subagent. |
| `prompts/stylist.md` | System prompt for `stylist` subagent. |
| `prompts/framer.md` | System prompt for `framer` subagent. |
| `prompts/deduplicator.md` | System prompt for `deduplicator` subagent. |

Convention: one markdown prompt per agent, referenced by `system_prompt_path` in the agent config (see `prompts/general-purpose.md`).

### 8.4 No changes to existing files

This design does not require modifying `src/agentic_baseline/workflow/state.py`, `src/agentic_baseline/agents.py`, `src/agentic_baseline/config/experiments.yaml`, or `src/agentic_baseline/reporting/schemas.py`. New workflow code imports and reuses them.

---

## 9. Configuration-to-graph mapping summary

The workflow builder should read the active experiment via `src/agentic_baseline/config/loader.py`:

```text
get_experiment("high_level")  →  agents [argument_finder, argument_analyst, finaliser], subagents {}, delegation disabled
get_experiment("low_level")   →  agents [argument_finder, argument_analyst, finaliser], subagents per agent, delegation explicit
```

- `decomposition: high` → build `high_level.py` graph; ignore `subagents`.
- `decomposition: low` → build `low_level.py` graph; wire each agent's subagent tools from `subagents[agent_name]`.
- `execution: parallel` → enable concurrent execution of independent subagent nodes within a parent; top-level nodes remain sequential due to data dependencies.
- `delegation: disabled` → agents get only base tools (`src/agentic_baseline/tools/api.py`).
- `delegation: explicit` → agents get base tools + subagent tools.

---

## 10. Open questions / assumptions (for implementation phase)

1. The exact LangChain mechanism for exposing a `CompiledStateGraph` subagent as a tool of a parent agent built with `create_agent` (e.g. tool-wrapping vs. LangGraph `send` API) should be confirmed during implementation; this design assumes subagent graphs can be wrapped as LangChain tools named by subagent id.
2. Whether `stylist` under `finaliser` depends on `deduplicator`'s output (sequential) or can run in parallel should be confirmed; the design allows either, defaulting to parallel if independent.
3. Recursion limit, max tool calls per node, and max steps values are tuning parameters and should be drawn from config or constants rather than hardcoded.
4. Whether a preceding researcher step populates `found_documents` / `research_results` before `argument_finder` runs, or whether `argument_finder` calls `search_documents` itself, is an implementation detail; the state supports both.
