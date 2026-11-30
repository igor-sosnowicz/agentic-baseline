# Agent Configuration, System Prompt, and Tool Assignment Design

**Repository:** `/home/igor/agentic-baseline`
**Status:** Design only — no implementation code is included in this document.
**Task domain:** Argument analysis on provided documents (`data/documents/*.txt`, a religion/science corpus).

---

## 1. Overview and goals

This document designs the agent configurations, system prompts, and tool assignments needed to support the six experiment variants formed by combining:

| Dimension | Values |
|---|---|
| Decomposition level | `none` (baseline), `high` (high_level), `low` (low_level) |
| Agent family | `general-purpose` (task-agnostic), `task-specific` (custom, task-optimized) |

Six experiment variants: `baseline-general-purpose`, `baseline-task-specific`, `high_level-general-purpose`, `high_level-task-specific`, `low_level-general-purpose`, `low_level-task-specific`.

### Conformance to existing code

All new configs and prompts must conform to the existing formats and reference the existing classes/functions exactly:

- Config format — `agent-configs/general-purpose.yaml` (fields: `name`, `model_provider`, `model`, `reasoning_effort`, `tools`, `system_prompt_path`, `agent_state`).
- Existing prompt — `prompts/general-purpose.md` (sections: `Role`, `Argument Analysis`, `Output`).
- Exported tools — `src/agentic_baseline/tools/api.py`: `find_websites`, `access_website`, `search_documents`, `read_document`, `save_report`.
- Agent states — `src/agentic_baseline/agent_states.py`: `GeneralAgentState`, `ResearcherAgentState`.
- Workflow state — `src/agentic_baseline/workflow/state.py`: `AgentState` (TypedDict with `run_id`, `experiment_name`, `task`, `found_documents`, `research_results`, `analysis_results`, `claims`, `evidence`, `argument_candidates`, `argument_pairs`, `final_report`, `report_answer`, `errors`, `status`).
- Data models — `src/agentic_baseline/data_types.py`: `AgentConfig` (Pydantic; `response_format` is `ProviderStrategy[BaseModel] | None`), `InterpretativeFrame` StrEnum, `ArgumentAnalysis`, `ArgumentAnalysisWithFrame`, `ArgumentAnalysisResult`.
- Report schemas — `src/agentic_baseline/reporting/schemas.py`: `Report`, `ReportArgument`, `ArgumentRelation` (`RelationType`: `COUNTERARGUES`, `SUPPORTS`, `QUALIFIES`, `CONTRADICTS`, `RELATED_TO`), `ReportFinding`, `ReportSource`.
- Experiment definitions — `src/agentic_baseline/config/experiments.yaml` (`active_experiment: baseline`; experiments `baseline`/`high_level`/`low_level` with `decomposition`, `delegation`, `execution`, `agents`, `subagents`).

### Global defaults (matching the existing `general-purpose` agent)

Unless noted otherwise, every agent uses:

- `model_provider`: `google`
- `model`: `gemini-2.5-flash`
- `reasoning_effort`: `medium`
- `agent_state`: `GeneralAgentState` (from `src/agentic_baseline/agent_states.py`)

`ResearcherAgentState` is available but not adopted by this design; all agents use `GeneralAgentState` to stay consistent with the existing `general-purpose` config.

### Golden Dataset constraint

All task-specific prompts are **custom-authored** and optimized for the argument-analysis task on the provided religion/science documents. No prompt content is fetched from, or derived from, any "Golden Dataset."

---

## 2. Agent inventory

Twenty named agent roles across two families; one already exists (`general-purpose`), nineteen are new.

### General-purpose family (task-agnostic)

| # | Role | Exists? | Primary experiment usage |
|---|---|---|---|
| 1 | `general-purpose` | **Yes** (`agent-configs/general-purpose.yaml`) | `baseline-general-purpose` |
| 2 | `general-purpose-argument-finder` | No | `high_level-general-purpose`, `low_level-general-purpose` |
| 3 | `general-purpose-argument-analyst` | No | `high_level-general-purpose`, `low_level-general-purpose` |
| 4 | `general-purpose-finaliser` | No | `high_level-general-purpose`, `low_level-general-purpose` |
| 5 | `general-purpose-claim-finder` | No | `low_level-general-purpose` (subagent of `argument-finder`) |
| 6 | `general-purpose-evidence-matcher` | No | `low_level-general-purpose` (subagent of `argument-finder`) |
| 7 | `general-purpose-argument-combiner` | No | `low_level-general-purpose` (subagent of `argument-finder`) |
| 8 | `general-purpose-stylist` | No | `low_level-general-purpose` (subagent of `argument-analyst` **and** `finaliser`) |
| 9 | `general-purpose-framer` | No | `low_level-general-purpose` (subagent of `argument-analyst`) |
| 10 | `general-purpose-deduplicator` | No | `low_level-general-purpose` (subagent of `finaliser`) |

### Task-specific family (custom, task-optimized)

| # | Role | Exists? | Primary experiment usage |
|---|---|---|---|
| 11 | `task-specific` | No | `baseline-task-specific` |
| 12 | `task-specific-argument-finder` | No | `high_level-task-specific`, `low_level-task-specific` |
| 13 | `task-specific-argument-analyst` | No | `high_level-task-specific`, `low_level-task-specific` |
| 14 | `task-specific-finaliser` | No | `high_level-task-specific`, `low_level-task-specific` |
| 15 | `task-specific-claim-finder` | No | `low_level-task-specific` (subagent of `argument-finder`) |
| 16 | `task-specific-evidence-matcher` | No | `low_level-task-specific` (subagent of `argument-finder`) |
| 17 | `task-specific-argument-combiner` | No | `low_level-task-specific` (subagent of `argument-finder`) |
| 18 | `task-specific-stylist` | No | `low_level-task-specific` (subagent of `argument-analyst` **and** `finaliser`) |
| 19 | `task-specific-framer` | No | `low_level-task-specific` (subagent of `argument-analyst`) |
| 20 | `task-specific-deduplicator` | No | `low_level-task-specific` (subagent of `finaliser`) |

Naming convention: `<family>-<role>.yaml` under `agent-configs/`, and `<family>-<role>.md` under `prompts/`. The existing `general-purpose` files keep their names (no `-<role>` suffix).

---

## 3. Per-agent specifications

Model/provider defaults (`google` / `gemini-2.5-flash` / `medium`) and `agent_state: GeneralAgentState` apply to every agent and are not repeated per row.

| Role | Config filename | Prompt file | Tools assigned | `response_format` | Experiment variants |
|---|---|---|---|---|---|
| `general-purpose` | `agent-configs/general-purpose.yaml` (exists) | `prompts/general-purpose.md` (exists) | `find_websites`, `access_website`, `search_documents`, `read_document`, `save_report` | none | `baseline-general-purpose` |
| `task-specific` | `agent-configs/task-specific.yaml` | `prompts/task-specific.md` | `search_documents`, `read_document`, `save_report` | `Report` | `baseline-task-specific` |
| `argument-finder` (GP) | `agent-configs/general-purpose-argument-finder.yaml` | `prompts/general-purpose-argument-finder.md` | `search_documents`, `read_document` | `ArgumentAnalysisResult` | `high_level-general-purpose`, `low_level-general-purpose` |
| `task-specific-argument-finder` | `agent-configs/task-specific-argument-finder.yaml` | `prompts/task-specific-argument-finder.md` | `search_documents`, `read_document` | `ArgumentAnalysisResult` | `high_level-task-specific`, `low_level-task-specific` |
| `argument-analyst` (GP) | `agent-configs/general-purpose-argument-analyst.yaml` | `prompts/general-purpose-argument-analyst.md` | none | `ArgumentAnalysisResult` | `high_level-general-purpose`, `low_level-general-purpose` |
| `task-specific-argument-analyst` | `agent-configs/task-specific-argument-analyst.yaml` | `prompts/task-specific-argument-analyst.md` | none | `ArgumentAnalysisResult` (items typed `ArgumentAnalysisWithFrame`) | `high_level-task-specific`, `low_level-task-specific` |
| `finaliser` (GP) | `agent-configs/general-purpose-finaliser.yaml` | `prompts/general-purpose-finaliser.md` | `save_report` | `Report` | `high_level-general-purpose`, `low_level-general-purpose` |
| `task-specific-finaliser` | `agent-configs/task-specific-finaliser.yaml` | `prompts/task-specific-finaliser.md` | `save_report` | `Report` | `high_level-task-specific`, `low_level-task-specific` |
| `claim-finder` (GP) | `agent-configs/general-purpose-claim-finder.yaml` | `prompts/general-purpose-claim-finder.md` | `search_documents` | none | `low_level-general-purpose` |
| `task-specific-claim-finder` | `agent-configs/task-specific-claim-finder.yaml` | `prompts/task-specific-claim-finder.md` | `search_documents` | none | `low_level-task-specific` |
| `evidence-matcher` (GP) | `agent-configs/general-purpose-evidence-matcher.yaml` | `prompts/general-purpose-evidence-matcher.md` | `search_documents`, `read_document` | none | `low_level-general-purpose` |
| `task-specific-evidence-matcher` | `agent-configs/task-specific-evidence-matcher.yaml` | `prompts/task-specific-evidence-matcher.md` | `search_documents`, `read_document` | none | `low_level-task-specific` |
| `argument-combiner` (GP) | `agent-configs/general-purpose-argument-combiner.yaml` | `prompts/general-purpose-argument-combiner.md` | none | `ArgumentAnalysisResult` | `low_level-general-purpose` |
| `task-specific-argument-combiner` | `agent-configs/task-specific-argument-combiner.yaml` | `prompts/task-specific-argument-combiner.md` | none | `ArgumentAnalysisResult` | `low_level-task-specific` |
| `stylist` (GP) | `agent-configs/general-purpose-stylist.yaml` | `prompts/general-purpose-stylist.md` | none | none | `low_level-general-purpose` |
| `task-specific-stylist` | `agent-configs/task-specific-stylist.yaml` | `prompts/task-specific-stylist.md` | none | none | `low_level-task-specific` |
| `framer` (GP) | `agent-configs/general-purpose-framer.yaml` | `prompts/general-purpose-framer.md` | none | none | `low_level-general-purpose` |
| `task-specific-framer` | `agent-configs/task-specific-framer.yaml` | `prompts/task-specific-framer.md` | none | none | `low_level-task-specific` |
| `deduplicator` (GP) | `agent-configs/general-purpose-deduplicator.yaml` | `prompts/general-purpose-deduplicator.md` | none | `ArgumentAnalysisResult` | `low_level-general-purpose` |
| `task-specific-deduplicator` | `agent-configs/task-specific-deduplicator.yaml` | `prompts/task-specific-deduplicator.md` | none | `ArgumentAnalysisResult` | `low_level-task-specific` |

### Tool-assignment rationale per role

- **`general-purpose` (baseline):** all five tools. Matches the existing config; a general research agent may need web discovery (`find_websites`/`access_website`) plus local-document retrieval and report saving.
- **`task-specific` (baseline):** `search_documents`, `read_document`, `save_report`. The task domain is the **provided local documents only** (`data/documents/*.txt`), so web tools (`find_websites`, `access_website`) are unnecessary and are excluded to reduce cost, latency, and off-topic browsing. `save_report` is retained so the baseline emits a validated `Report`.
- **`argument-finder`:** `search_documents`, `read_document`. Locates candidate argument-bearing documents, then reads their full text to extract claims. No web tools; no `save_report` (report assembly belongs to `finaliser`).
- **`argument-analyst`:** none. Operates on claims/evidence already placed in workflow state; rhetorical-style and (task-specific) frame assessment is model judgment ("uses own assessment"), so no external tool is required.
- **`finaliser`:** `save_report`. Assembles findings, arguments, relations, and sources into a validated `Report` and persists it. No retrieval tools; it consumes state produced by earlier agents.
- **`claim-finder`:** `search_documents`. Narrow, claim-targeted retrieval to surface the most relevant documents before evidence matching.
- **`evidence-matcher`:** `search_documents`, `read_document`. Finds supporting documents by query, then reads full text to extract verbatim evidence for a claim.
- **`argument-combiner`:** none. Pure synthesis: merges claims (from `claim-finder`) and evidence (from `evidence-matcher`) into `ArgumentAnalysis` objects held in state. No tool needed.
- **`stylist`:** none. Assesses rhetorical style of each argument from state; own assessment, no tool.
- **`framer`:** none. Assigns an `InterpretativeFrame` (from `data_types.py`) to each argument from state; own assessment, no tool.
- **`deduplicator`:** none. Deduplicates candidate arguments from state while preserving meaningfully different positions; no tool.

### Notes on `response_format`

`response_format` is the `ProviderStrategy[BaseModel] | None` field of `AgentConfig` (`src/agentic_baseline/data_types.py`).

- `Report` (`src/agentic_baseline/reporting/schemas.py`): used by `finaliser` and `task-specific` baseline, which emit the complete, schema-validated report.
- `ArgumentAnalysisResult` (`src/agentic_baseline/data_types.py`): used by `argument-finder`/`argument-combiner`/`deduplicator`, which produce a list of `ArgumentAnalysis` (`claim`, `evidence`, `style`).
- `ArgumentAnalysisResult` with items typed `ArgumentAnalysisWithFrame`: used by `task-specific-argument-analyst`, which additionally sets `interpretative_frame` (`InterpretativeFrame` StrEnum).
- `none`: free-text or state-field output (baseline `general-purpose`, `claim-finder`, `evidence-matcher`, `stylist`, `framer`).

---

## 4. Prompt design

### Standard section template

Every new system-prompt file (`prompts/<family>-<role>.md`) should use these sections, mirroring the structure of the existing `prompts/general-purpose.md`:

1. **Role** — who the agent is and its position in the workflow (standalone vs. subagent, and which parent delegates to it).
2. **Task** — the concrete step the agent must perform (retrieve, read, analyse, style, frame, combine, deduplicate, or report).
3. **Tools** — which of the five exported tools the agent may call, their purpose, and when to use (or not use) them.
4. **Output format** — the exact shape of the answer, tied to the agent's `response_format` (Pydantic schema or free text).
5. **Constraints** — hard rules (e.g., do not invent claims/evidence/sources; source `document_id` must come from `search_documents`; `document_id` must match `^[a-f0-9]{16}$`; an argument cannot relate to itself; no duplicate relationships).

An optional **Examples** section may be added for structured-output agents.

### Per-prompt specification

| Prompt file | Key emphasis in each section | Structured output alignment |
|---|---|---|
| `prompts/general-purpose.md` (exists) | Keep existing `Role` / `Argument Analysis` / `Output` sections. | none (free text, user-requested format) |
| `prompts/task-specific.md` | Role: task-specific argument analyst on provided religion/science docs. Task: end-to-end argument analysis and report. Tools: only local-document tools + `save_report`. Output: `Report` schema. Constraints: use only `data/documents/*.txt`; no web; no invented sources. | `Report` |
| `prompts/*-argument-finder.md` | Role: finder of arguments in documents. Task: search and read documents to identify central claims and supporting evidence. Output: list of `ArgumentAnalysis`. Constraints: claims must be grounded in read documents; evidence quoted from source. | `ArgumentAnalysisResult` |
| `prompts/*-argument-analyst.md` | Role: analyst of identified arguments. Task: describe rhetorical style and (task-specific) assign an `InterpretativeFrame`. Output: `ArgumentAnalysis` list; task-specific items carry `interpretative_frame`. Constraints: frame must be one of the 15 `InterpretativeFrame` values; do not assume opposition from shared topic/style. | `ArgumentAnalysisResult` (task-specific: `ArgumentAnalysisWithFrame` items) |
| `prompts/*-finaliser.md` | Role: report assembler. Task: combine findings/arguments/relations/sources into final report and save. Output: `Report`. Constraints: every `source.document_id` must exist and match the 16-hex pattern; argument IDs unique; no self-relations; at least one finding or argument. | `Report` |
| `prompts/*-claim-finder.md` | Role: claim locator (subagent of `argument-finder`). Task: retrieve claim-relevant documents only. Output: free text / state `claims`. Constraints: no evidence extraction (delegated to `evidence-matcher`). | none |
| `prompts/*-evidence-matcher.md` | Role: evidence locator (subagent of `argument-finder`). Task: find and read documents supporting each claim; extract evidence quotes. Output: free text / state `evidence`. Constraints: evidence must be traceable to a `document_id` from `search_documents`. | none |
| `prompts/*-argument-combiner.md` | Role: argument assembler (subagent of `argument-finder`). Task: merge claims and evidence into `ArgumentAnalysis` objects (`claim`, `evidence`, `style`). Output: `ArgumentAnalysisResult`. Constraints: no unsupported claims; preserve meaningfully different positions. | `ArgumentAnalysisResult` |
| `prompts/*-stylist.md` | Role: stylistic assessor (subagent of `argument-analyst` and `finaliser`). Task: assign a `style` string to each argument from state. Output: free text / state. Constraints: style describes rhetorical manner, not truth of the claim. | none |
| `prompts/*-framer.md` | Role: interpretative-frame assigner (subagent of `argument-analyst`). Task: map each argument to exactly one `InterpretativeFrame`. Output: free text / state. Constraints: frame must be one of the 15 `InterpretativeFrame` values from `data_types.py`. | none |
| `prompts/*-deduplicator.md` | Role: deduplicator (subagent of `finaliser`). Task: remove duplicate arguments while preserving meaningfully different positions. Output: `ArgumentAnalysisResult`. Constraints: deduplicate by meaning, not wording; keep unique argument IDs. | `ArgumentAnalysisResult` |

### How task-specific prompts differ from general-purpose prompts

- **Custom and task-optimized:** task-specific prompts reference the religion/science document corpus, the `InterpretativeFrame` codebook, and the `Report`/`ReportArgument`/`ArgumentRelation` schemas explicitly; general-purpose prompts remain domain-neutral.
- **Tool scope:** task-specific prompts exclude web tools (`find_websites`, `access_website`) because the task uses only provided documents; general-purpose prompts retain them.
- **Structured output:** task-specific baseline and analysts enforce stricter schemas (`Report`, `ArgumentAnalysisWithFrame`) than the free-text general-purpose baseline.
- **Golden Dataset:** none of the task-specific prompt content is sourced from a Golden Dataset; all are authored for this task.

---

## 5. Workflow decomposition mapping

Mapping follows `src/agentic_baseline/config/experiments.yaml` (`baseline` = none/disabled; `high_level` = high/disabled; `low_level` = low/explicit; `execution: parallel` throughout).

### `baseline` (decomposition: none, delegation: disabled)

- **Variants:** `baseline-general-purpose`, `baseline-task-specific`.
- **Agents:** a single agent (`general-purpose` or `task-specific`) performs the whole task: retrieve, analyse, and report.
- **Subagents:** none (`subagents: {}`).
- **Delegation:** disabled — no agent hands work to another.
- **State usage:** the single agent writes to `found_documents`, `analysis_results`, `final_report`, `report_answer`; errors/status tracked via `errors`, `status`.

### `high_level` (decomposition: high, delegation: disabled)

- **Variants:** `high_level-general-purpose`, `high_level-task-specific`.
- **Agents:** `argument-finder` → `argument-analyst` → `finaliser` (top-level agents only; orchestration via shared `AgentState`, execution parallel).
- **Subagents:** none (`subagents: {}`).
- **Delegation:** disabled between the three top-level agents; each performs its full role internally without spawning subagents.
- **State flow:**
  - `argument-finder` writes `analysis_results` / `argument_candidates` (claims + evidence).
  - `argument-analyst` reads `analysis_results`, writes styled/framed arguments back to `analysis_results` / `argument_pairs`.
  - `finaliser` reads `analysis_results`, writes `final_report` and calls `save_report`.

### `low_level` (decomposition: low, delegation: explicit)

- **Variants:** `low_level-general-purpose`, `low_level-task-specific`.
- **Agents:** same three top-level agents as high_level, but each delegates explicitly to subagents.
- **Subagent mapping** (from `experiments.yaml`):
  - `argument-finder` → `claim-finder`, `evidence-matcher`, `argument-combiner`
  - `argument-analyst` → `stylist`, `framer`
  - `finaliser` → `stylist`, `deduplicator`
- **Delegation:** explicit — `stylist` is shared by `argument-analyst` and `finaliser`.
- **State flow (low-level):**
  - `claim-finder` → writes `claims` (state field).
  - `evidence-matcher` → writes `evidence` (state field).
  - `argument-combiner` → reads `claims` + `evidence`, writes `argument_candidates` (`ArgumentAnalysisResult`).
  - `stylist` (under `argument-analyst`) → reads `argument_candidates`, annotates `style`.
  - `framer` → reads `argument_candidates`, annotates `interpretative_frame` (`InterpretativeFrame`).
  - `stylist` (under `finaliser`) and `deduplicator` → finalize arguments, write `final_report`; `deduplicator` removes duplicates.

---

## 6. File layout

Proposed new files (all under the repository root):

### `agent-configs/` (YAML configs)

Existing:
- `agent-configs/general-purpose.yaml` (already exists)

New (general-purpose family):
- `agent-configs/general-purpose-argument-finder.yaml`
- `agent-configs/general-purpose-argument-analyst.yaml`
- `agent-configs/general-purpose-finaliser.yaml`
- `agent-configs/general-purpose-claim-finder.yaml`
- `agent-configs/general-purpose-evidence-matcher.yaml`
- `agent-configs/general-purpose-argument-combiner.yaml`
- `agent-configs/general-purpose-stylist.yaml`
- `agent-configs/general-purpose-framer.yaml`
- `agent-configs/general-purpose-deduplicator.yaml`

New (task-specific family):
- `agent-configs/task-specific.yaml`
- `agent-configs/task-specific-argument-finder.yaml`
- `agent-configs/task-specific-argument-analyst.yaml`
- `agent-configs/task-specific-finaliser.yaml`
- `agent-configs/task-specific-claim-finder.yaml`
- `agent-configs/task-specific-evidence-matcher.yaml`
- `agent-configs/task-specific-argument-combiner.yaml`
- `agent-configs/task-specific-stylist.yaml`
- `agent-configs/task-specific-framer.yaml`
- `agent-configs/task-specific-deduplicator.yaml`

### `prompts/` (Markdown system prompts)

Existing:
- `prompts/general-purpose.md` (already exists)

New (general-purpose family):
- `prompts/general-purpose-argument-finder.md`
- `prompts/general-purpose-argument-analyst.md`
- `prompts/general-purpose-finaliser.md`
- `prompts/general-purpose-claim-finder.md`
- `prompts/general-purpose-evidence-matcher.md`
- `prompts/general-purpose-argument-combiner.md`
- `prompts/general-purpose-stylist.md`
- `prompts/general-purpose-framer.md`
- `prompts/general-purpose-deduplicator.md`

New (task-specific family):
- `prompts/task-specific.md`
- `prompts/task-specific-argument-finder.md`
- `prompts/task-specific-argument-analyst.md`
- `prompts/task-specific-finaliser.md`
- `prompts/task-specific-claim-finder.md`
- `prompts/task-specific-evidence-matcher.md`
- `prompts/task-specific-argument-combiner.md`
- `prompts/task-specific-stylist.md`
- `prompts/task-specific-framer.md`
- `prompts/task-specific-deduplicator.md`

### Files not changed by this design

- `src/agentic_baseline/tools/api.py` — tool set reused as-is.
- `src/agentic_baseline/agent_states.py` — `GeneralAgentState` reused for all agents.
- `src/agentic_baseline/workflow/state.py` — `AgentState` reused; no new fields required.
- `src/agentic_baseline/data_types.py` — `ArgumentAnalysis`, `ArgumentAnalysisWithFrame`, `ArgumentAnalysisResult`, `InterpretativeFrame` reused for structured output.
- `src/agentic_baseline/reporting/schemas.py` — `Report`, `ReportArgument`, `ArgumentRelation`, `ReportFinding`, `ReportSource` reused for structured output.
- `src/agentic_baseline/config/experiments.yaml` — experiment definitions reused as-is; this design maps agents to them.

---

## 7. Conformance and assumptions

1. All agents share `model_provider: google`, `model: gemini-2.5-flash`, `reasoning_effort: medium`, `agent_state: GeneralAgentState`, matching the existing `general-purpose` config.
2. Tool assignments draw only from the five tools exported by `src/agentic_baseline/tools/api.py`; no new tools are proposed.
3. Structured output uses only existing Pydantic models from `src/agentic_baseline/data_types.py` and `src/agentic_baseline/reporting/schemas.py`; no new models are proposed.
4. Task-specific prompts are custom-authored for the religion/science document argument-analysis task and are not sourced from any Golden Dataset.
5. The count discrepancy in the task brief (two families of 10 roles each = 20 named roles, 1 existing) is resolved by enumerating all listed roles explicitly; every listed role is covered above.