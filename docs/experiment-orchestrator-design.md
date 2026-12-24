# Experiment Orchestrator & Reproducibility Design

**Status:** Proposed (design only — no implementation code)
**Repository:** `/home/igor/agentic-baseline`
**Stack:** Python 3.13+, uv, LangChain / LangGraph, Pydantic, pytest

---

## 1. Goals and non-goals

### Goals
- Run reproducible agent experiments across task decomposition levels: none / high / low, across two task framings ("general" single-agent and "task" multi-agent).
- Reuse the existing monitoring stack (`RunContext`, `EventLogger`, `ExperimentCallbackHandler`) and the existing config model (`config/experiments.yaml`, `get_experiment`, `build_agent`).
- Make every run fully auditable: seed, config hash, environment fingerprint, per-run metrics, and all artifacts under `data/experiments/`.
- Aggregate per-run metrics across the six variants and N runs into a comparison report (mean/std of performance and cost per variant).
- Provide a repeatable procedure to verify that two runs of the same variant are reproducible.

### Non-goals (out of scope for this design)
- Changing `run_baseline`, `RunContext`, `EventLogger`, `ExperimentCallbackHandler`, or `config/experiments.yaml`. Existing modules stay untouched; new modules compose them.
- Altering `AgentState`, `AgentConfig`, or the `Report`/`save_report` reporting schema.
- Guaranteeing bitwise LLM determinism (model providers are external); the design records everything needed to *audit* reproducibility and enforces the controllable factors (seed, temperature=0, pinned config/prompts).

---

## 2. Existing patterns we must conform to

| Existing element | Location | Role in the new design |
|---|---|---|
| `run_baseline(task, instance_id)` | `src/agentic_baseline/experiments/runner.py` | Reference implementation of a single-agent run; new per-variant runners follow the same structure (context → event logger → build agent → invoke with callback → save result.json/metrics.json/events.jsonl). |
| `RunContext.create(experiment_id, instance_id)` | `src/agentic_baseline/monitoring/context.py` | Produces `run_id`, `trace_id`, `output_dir = data/experiments/<experiment_id>/run_<run_id>/`. Reused verbatim for every orchestrator run. |
| `EventLogger(path).log(event_type, **data)` | `src/agentic_baseline/monitoring/events.py` | Appends one JSON object per line to `events.jsonl`. Reused for all experiment lifecycle and model/tool events. |
| `ExperimentCallbackHandler(context, logger, agent_id, model_name)` | `src/agentic_baseline/monitoring/callbacks.py` | Tracks `model_calls`, `tool_calls`, input/output/cache/reasoning tokens, `total_cost_usd`; `get_metrics()` returns a dict. Reused per agent, per run; metrics aggregated across sub-agents for multi-agent runs. |
| `load_config()` / `get_experiment(name)` | `src/agentic_baseline/config/loader.py` | Reads `config/experiments.yaml`; supplies `ExperimentConfig` (decomposition, delegation, execution, agents, subagents) for each variant. |
| `build_agent(agent_config)` / `load_agent_config(filename)` | `src/agentic_baseline/agents.py` | Builds one agent (hardcodes `temperature=0`). Used by `run_decomposition_workflow` for every agent in a variant. |
| `AgentConfig` | `src/agentic_baseline/data_types.py` | Pydantic model: `name`, `model`, `model_provider`, `reasoning_effort`, `tools`, `system_prompt_path`, `agent_state`, `response_format`; `get_system_prompt()` reads the prompt file. |
| `DecompositionLevel` / `DelegationMode` / `ExecutionMode` / `ExperimentConfig` | `src/agentic_baseline/config/schemas.py` | Enum values `none`/`high`/`low`, `disabled`/`explicit`, `sequential`/`parallel`; validation rules already encode which combinations are legal. |
| `AgentState` | `src/agentic_baseline/workflow/state.py` | TypedDict shared by multi-agent LangGraph workflows (`run_id`, `experiment_name`, `task`, findings/claims/evidence/arguments, `final_report`, `errors`, `status`, …). |
| `save_json(path, data)` | `src/agentic_baseline/monitoring/storage.py` | Generic JSON writer reused by new modules for reproducibility / manifest / comparison artifacts. |
| `PROJECT_ROOT` | `src/agentic_baseline/constants.py` | Root for all `data/experiments/...` output paths. |
| `experiments/schemas.py` | `src/agentic_baseline/experiments/schemas.py` | Currently empty; this design proposes the experiment-result/comparison schemas live here (separate from `reporting/schemas.py`, which describes document reports, not experiment metrics). |

Current `config/experiments.yaml` defines three experiments:

```yaml
experiments:
  baseline:     { decomposition: none, delegation: disabled, execution: parallel, agents: [general_purpose], subagents: {} }
  high_level:   { decomposition: high,  delegation: disabled, execution: parallel, agents: [argument_finder, argument_analyst, finaliser], subagents: {} }
  low_level:    { decomposition: low,   delegation: explicit, execution: parallel, agents: [argument_finder, argument_analyst, finaliser], subagents: {...} }
```

---

## 3. Variant and decomposition model

### 3.1 Six variants

Variants combine a task framing axis (`general` vs `task`) with a decomposition level (`none`/`high`/`low`). Variant names follow the pattern `{task_framing}_{decomposition}`:

| Variant | Task framing | Decomposition | Experiment (yaml key) | Agent topology |
|---|---|---|---|---|
| `general_none` | general | none | `baseline` | Single `general-purpose` agent; task sent as-is. |
| `general_high` | general | high | `high_level` | Single `general-purpose` agent; instructed internally to decompose at high level. |
| `general_low` | general | low | `low_level` | Single `general-purpose` agent; instructed internally to decompose at low level. |
| `task_none` | task | none | `baseline` | Single `general-purpose` agent (baseline topology), task framed as a task request. |
| `task_high` | task | high | `high_level` | LangGraph workflow: `argument_finder` → `argument_analyst` → `finaliser`, no delegation. |
| `task_low` | task | low | `low_level` | LangGraph workflow: same three agents, each with explicit subagents (e.g. `claim_finder`, `evidence_matcher`, …). |

For `task_*` variants the agent list comes from `get_experiment(<yaml_key>).agents` and subagents from `.subagents`. For `general_*` variants the single agent is `load_agent_config("general-purpose")` and the decomposition level is conveyed through the task framing/instruction wrapper, not through subagents.

### 3.2 VariantSpec (design artifact)

A `VariantSpec` (Pydantic model or frozen dataclass — to be defined in `experiments/schemas.py`) describes one variant:

- `name: Literal["general_none","general_high","general_low","task_none","task_high","task_low"]`
- `task_framing: Literal["general","task"]`
- `decomposition: DecompositionLevel` ("none" | "high" | "low")
- `agent_configs: list[str]` — agent config filenames passed to `build_agent` / `load_agent_config`
- `experiment_name: str | None` — `config/experiments.yaml` key (`baseline` / `high_level` / `low_level`); used for `RunContext.experiment_id` and event metadata
- `subagents: dict[str, list[str]]` — from `get_experiment(...).subagents`, empty for none/high

The orchestrator keeps a static registry mapping the six variant names to their `VariantSpec`, derived from `config/experiments.yaml` so that config changes are reflected without editing the registry.

---

## 4. Orchestrator API

All functions are `async` (consistent with `run_baseline`). Signatures below are design proposals; bodies are not written here.

### 4.1 `run_decomposition_workflow` — one execution of one variant

```python
async def run_decomposition_workflow(
    *,
    task: str,
    instance_id: str | None = None,
    variant: str,  # one of the six variant names
    run_index: int,            # 0-based index within the variant's N runs
    seed: int,                 # per-run seed (derived from base seed + run_index)
) -> RunRecord:
```

**Behavior (design):**
1. Resolve the `VariantSpec` for `variant`; validate against `config/experiments.yaml` via `get_experiment`.
2. Set/record reproducibility state for this run: seed, config hash, environment fingerprint (see Section 5). Enforce `temperature=0` (Section 5.3).
3. Create `RunContext.create(experiment_id=<variant>, instance_id=instance_id-or-derived)` → `run_id`, `trace_id`, `output_dir`.
4. Create `EventLogger(context.output_dir / "events.jsonl")`; log `experiment_start` (task, variant, run_index, seed, config_hash, trace/instance/run ids).
5. Execute the agent topology:
   - **none / general variants:** single agent via `build_agent(load_agent_config(agent_configs[0]))` and `agent.ainvoke(...)` with one `ExperimentCallbackHandler(context, logger, agent_id, model_name)` — same shape as `run_baseline`.
   - **high / task_* variants:** LangGraph `StateGraph` over `AgentState` (from `workflow/state.py`) with one node per agent in `agent_configs`, each node calling `build_agent(...)` for that agent; execution mode from `ExperimentConfig.execution` (`parallel` / `sequential`); one `ExperimentCallbackHandler` per agent node, metrics summed across handlers.
   - **low variant:** same as high, plus explicit delegation: each agent node owns a sub-agent subgraph built from its entry in `subagents`; delegation hops logged as tool/model events with the sub-agent `agent_id`.
6. Extract final answer / report from the graph response; save `result.json` and `metrics.json` under `context.output_dir` (same fields as `run_baseline`, plus `variant`, `run_index`, `seed`, `config_hash`).
7. Save `reproducibility.json` (seed, config_hash, temperature, deterministic flag) and `environment.json` (fingerprint) under `context.output_dir`.
8. Log `experiment_end` or `experiment_error`; on failure save partial metrics (mirroring `run_baseline`'s error path), mark `RunRecord.status = "error"`, record `error_type`/`error`, and re-raise so the caller decides whether to continue.
9. Return `RunRecord` (see Section 4.4) containing run_id, output_dir, seed, config_hash, status, metrics, and a reference to result.json.

### 4.2 `run_experiment_variant` — N runs of one variant

```python
async def run_experiment_variant(
    *,
    task: str,
    instance_id: str | None = None,
    variant: str,  # one of the six variant names
    seed: int | None = None,          # base seed; if None, a random base seed is drawn and recorded
    num_runs: int = 3,                # default 3 runs per variant
) -> VariantResult:
```

**Behavior (design):**
- Validate `variant` against the six-name registry.
- If `seed` is `None`, draw a base seed from a seeded OS RNG and record it (the run is still reproducible because the seed is recorded; full determinism re-run requires passing the same `seed` explicitly).
- Derive per-run seeds deterministically from the base seed and `run_index` (e.g. hash-based derivation `derive_seed(base_seed, run_index)`), so run `i` always uses the same seed across re-runs of the suite.
- If `instance_id` is `None`, derive it deterministically from the task (short SHA-256 of the task) so the same task reuses a stable instance id; otherwise use the caller-supplied id.
- Run `run_decomposition_workflow` `num_runs` times sequentially (each call creates its own `RunContext`/`EventLogger`/callbacks, so runs do not share state).
- Failures in one run do not cancel the suite: the run is recorded with `status="error"` and the loop continues.
- Return `VariantResult` aggregating all `RunRecord`s for the variant, including the shared `config_hash` and a count of succeeded/failed runs.

### 4.3 `run_experiment_suite` — full experiment matrix

```python
async def run_experiment_suite(
    *,
    task: str,
    instance_id: str | None = None,
    variants: list[str] | None = None,   # default: all six variants
    seed: int | None = None,             # one base seed shared by the whole suite
    num_runs: int = 3,                   # runs per variant (default 3)
    compare: bool = True,                # whether to produce the comparison report
) -> SuiteResult:
```

**Behavior (design):**
- Default `variants` to all six names; otherwise validate each name.
- Create a suite output directory (Section 8): e.g. `data/experiments/suites/run_<suite_run_id>/`, where `suite_run_id` is a fresh `RunContext`-style uuid, plus a `suite_manifest.json`.
- For each variant, call `run_experiment_variant(task, instance_id, variant, seed, num_runs)`. Variants run sequentially (each variant spawns its own runs); parallelism across variants is a future option, not part of this design.
- If `compare=True`, hand all per-run metrics to the compare module (Section 6) and write `comparison.json` into the suite directory.
- Return `SuiteResult` with task, instance_id, num_runs, per-variant `VariantResult`s, the suite directory, and (optionally) the comparison summary.

### 4.4 Result data structures (design artifacts)

Defined in `experiments/schemas.py` (Pydantic models mirroring the dataclass shape):

- `RunRecord`: `variant`, `run_index`, `seed`, `instance_id`, `run_id`, `trace_id`, `output_dir`, `config_hash`, `status` ("ok" \| "error"), `error_type`/`error` (optional), `metrics` (dict from `get_metrics()` plus durations), `result_file` path.
- `VariantResult`: `variant`, `config_hash`, `experiment_name`, `runs: list[RunRecord]`, `succeeded`, `failed`.
- `SuiteResult`: `task`, `instance_id`, `base_seed`, `num_runs`, `variants: list[VariantResult]`, `suite_dir`, `comparison` (optional).

These are plain data carriers — no execution logic attached.

---

## 5. Reproducibility model

### 5.1 Seeds: setting and recording

For every run:
- **Python `random`:** `random.seed(run_seed)` at the start of `run_decomposition_workflow`.
- **`PYTHONHASHSEED`:** recorded in `environment.json` (it must be set before interpreter start to affect hash randomization; the orchestrator records the current value rather than attempting to change a running process).
- **Optional packages:** if `numpy` is installed, `numpy.random.seed(run_seed)`; this is optional and recorded as present/absent in the fingerprint.
- **Per-run seed derivation:** `run_seed = derive_seed(base_seed, run_index)` — a deterministic function so run `i` of a variant is identical across suite re-runs given the same `base_seed`. The derivation formula itself is recorded in `reproducibility.json`.
- **Recording:** `seed`, `base_seed`, `run_index`, `run_seed`, and the derivation method are written to `reproducibility.json` in the run output dir and to `RunRecord.seed`.

### 5.2 Config hash (SHA-256)

Each run computes a single content-addressed hash that binds together everything that can change the agent's behavior:

`config_hash = SHA-256(canonical_json({ agent_configs, prompts, experiment_config }))`

Inputs:
1. **Agent configs:** serialized `AgentConfig` data for every agent in the variant (`name`, `model`, `model_provider`, `reasoning_effort`, `tool names`, `agent_state`, `system_prompt_path`, `response_format` identity). Tool objects themselves are not executable config; their names are hashed.
2. **Prompts:** full text content of every `system_prompt_path` file referenced by the agent configs (read at hash time).
3. **Experiment config:** the `ExperimentConfig` dict from `get_experiment(...)` (decomposition, delegation, execution, agents, subagents).

The hash is computed with canonical JSON (`sort_keys=True`, stable float serialization) so that key reordering does not change the digest. It is stored as:
- `RunRecord.config_hash` and in the run's `reproducibility.json`;
- `metrics.json`/`result.json` carry `config_hash` so every artifact is traceable to the exact config version;
- `VariantResult.config_hash` confirms all N runs of a variant used identical config.

For diagnostics, component hashes may also be stored (`agent_config_hash`, `prompts_hash`, `experiment_config_hash`) but `config_hash` is the authoritative combined digest.

### 5.3 `temperature=0` enforcement

`agents.py::_build_chat_model` already hardcodes `temperature=0` for both supported providers. The orchestrator adds a guardrail, `enforce_temperature_zero(agent_configs)`, applied in `run_decomposition_workflow` before building any agent:

- Verify every agent is built through `build_agent` (which fixes `temperature=0`); reject any runner attempt to construct a chat model directly with a non-zero temperature.
- Record `temperature=0` and `temperature_enforced: true` in `reproducibility.json`.
- If a future agent config introduced an explicit temperature field, the guardrail must raise `ValueError` rather than silently overriding — reproducibility failures must be loud, not silent.

Residual non-determinism from the model provider (sampling, floating point, retries) cannot be eliminated client-side; it is documented as a known limitation, mitigated by temperature=0 and by comparing runs with tolerance-based verification (Section 5.7).

### 5.4 Environment fingerprint

Captured once per suite (and re-checked per run if the environment may have changed), stored as `environment.json` in each run dir:

- Python implementation and version (`sys.version`, `platform.python_version()`)
- OS / platform (`platform.platform()`)
- Key package versions via `importlib.metadata.version`: `langchain`, `langgraph`, `langchain-google-genai` or `langchain-openrouter` (whichever provider the agents use), `pydantic`, `pyyaml`, `pytest` (when present), plus `agentic-baseline` itself.
- Whether optional reproducibility dependencies (e.g. numpy) are present.

Two runs are considered environmentally compatible only if fingerprints match; mismatches are reported as a reproducibility caveat, not a hard failure, since environment drift does not always change outputs.

### 5.5 Deterministic output naming

Per run (existing pattern, preserved): `data/experiments/<experiment_id>/run_<run_id>/` with `run_id = uuid4()` from `RunContext.create`. The uuid guarantees collision-free, parallel-safe directories.

To make runs *locatable* deterministically, the orchestrator additionally:
- Writes `runs_manifest.json` per variant (in the experiment dir) mapping `run_index → run_id → output_dir → seed → config_hash`.
- Creates a deterministic alias/symlink `run_<run_index>_<seed>` (or a manifest entry; symlink only where filesystem supports it) so a specific run can be found without parsing uuid dirs.
- Writes a `latest` pointer per variant pointing at the most recent completed run dir.
- Suite dir: `data/experiments/suites/run_<suite_run_id>/` with `suite_manifest.json` and `comparison.json`.

Reproducibility verification is keyed on `config_hash` + `seed` + `environment fingerprint`, not on path predictability; paths are made traceable via the manifests.

### 5.6 Number of runs

`num_runs` defaults to **3** for both `run_experiment_variant` and `run_experiment_suite`. The caller may override it; 1 is allowed (smoke run), larger values improve the mean/std estimate in Section 6.

---

## 6. Metrics aggregation

### 6.1 Per-run metrics collected

Every run produces (same shape as `run_baseline` `metrics_data`, extended):

- `total_duration_ms`, `agent_build_duration_ms`, `agent_execution_duration_ms` (wall-clock, nanosecond → ms)
- From `ExperimentCallbackHandler.get_metrics()`: `model_calls`, `tool_calls`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `reasoning_tokens`, `total_cost_usd`
- `config_hash`, `seed`, `run_index`, `status`, `error_type`/`error` (if failed)

For multi-agent (high/low) variants, metrics from each agent node's `ExperimentCallbackHandler` are summed into one run-level record; per-agent breakdown is preserved in `events.jsonl` (one handler per agent logs with its `agent_id`).

### 6.2 Comparison report

Across the six variants × N runs, the compare module (`experiments/compare.py`) produces:

- Per variant, per metric: `count`, `mean`, `std` (sample std; `None` if count < 2), `min`, `max`.
- Metrics summarized: total duration, execution duration, model calls, tool calls, input/output/cache/reasoning tokens, total cost USD.
- Derived: success rate per variant (`succeeded / num_runs`), failure rate.
- Ranking: variants ranked by mean cost and by mean duration (lower is better), with a note that N=3 is a small sample and std estimates are noisy.
- The config hash and environment fingerprint of the suite, so the report is bound to the exact config it describes.

Output: `comparison.json` in the suite directory, validated against schemas in `experiments/schemas.py` (models like `MetricSummary {mean, std, min, max, count}`, `VariantSummary`, `SuiteComparison`). Optionally rendered as markdown for human reading. The existing `reporting/save_report` / `Report` schema describes research documents, not experiment metrics, so comparison output uses the new experiments schemas rather than `save_report`.

### 6.3 Handling failed runs

Failed runs are excluded from mean/std computation but counted in `failed` / failure rate; the comparison report lists them by `run_id` with error type so an operator can distinguish "variant is unreliable" from "one-off API failure".

---

## 7. Workflow integration

### 7.1 Delegation to per-variant runners

`run_experiment_suite` → `run_experiment_variant` → `run_decomposition_workflow`. Each level adds only orchestration; no level re-implements agent invocation:

- `run_decomposition_workflow` owns the single-run lifecycle (context, logger, callbacks, build/invoke, save).
- `run_experiment_variant` owns repetition and seed derivation.
- `run_experiment_suite` owns the variant matrix and comparison.

### 7.2 Single agent vs multi-agent LangGraph workflows

| Decomposition | Topology | How `build_agent` is used | State |
|---|---|---|---|
| none / general_* | Single agent | One `build_agent(load_agent_config("general-purpose"))` call; `ainvoke` with one callback | Not applicable (single-agent response) |
| high / task_high | Multi-agent LangGraph | One `build_agent` per agent in `ExperimentConfig.agents`; each becomes a graph node | `AgentState` (from `workflow/state.py`) carrying `run_id`, `experiment_name`, `task`, research/analysis/arguments outputs, `final_report`, `status`, `errors` |
| low / task_low | Multi-agent + subagents | Same three top-level agents, plus one `build_agent` per subagent in `ExperimentConfig.subagents`; delegation edges between nodes | Same `AgentState`; subagent outputs appended via `operator.add`-annotated fields |

All variants keep the existing monitoring patterns: one `RunContext` per run, one `EventLogger` writing `events.jsonl`, one `ExperimentCallbackHandler(context, logger, agent_id, model_name)` per agent (multi-agent handlers are aggregated), `experiment_start` / `experiment_end` / `experiment_error` events, and `result.json` + `metrics.json` under the run output dir.

### 7.3 Error handling

- `run_decomposition_workflow` catches exceptions, logs `experiment_error`, saves partial `metrics.json` (mirroring `run_baseline`), records `status="error"`, and re-raises.
- `run_experiment_variant` catches per-run errors, records them in the `RunRecord`, and continues with remaining runs.
- `run_experiment_suite` never aborts the whole matrix because of a single failing run; the comparison report reflects failures via failure rates.

---

## 8. File layout

New files:

| File | Purpose |
|---|---|
| `src/agentic_baseline/experiments/orchestrator.py` | `run_experiment_suite`, `run_experiment_variant`, `run_decomposition_workflow`; variant registry; `RunRecord`/`VariantResult`/`SuiteResult` carriers; error handling policy. |
| `src/agentic_baseline/experiments/reproducibility.py` | Seed setup/derivation (`random`, optional `numpy`, `PYTHONHASHSEED` recording); `compute_config_hash` (SHA-256 over agent configs + prompts + experiment config); `enforce_temperature_zero`; `capture_environment_fingerprint`; `reproducibility.json`/`environment.json` writers; `verify_reproducibility(...)` procedure. |
| `src/agentic_baseline/experiments/compare.py` | Per-run metric collection; per-variant mean/std aggregation; `SuiteComparison` report; `comparison.json` writer; failure-rate handling. |
| `src/agentic_baseline/experiments/schemas.py` | (Already exists, empty.) Pydantic models: `MetricSummary`, `VariantSummary`, `SuiteComparison`, `RunRecord`, `VariantResult`, `SuiteResult`, `EnvironmentFingerprint`, `VariantSpec`. |

No changes to existing modules; new modules import and reuse them. Optional future additions (not part of this design): CLI flags in `src/agentic_baseline/main.py` (`--variants`, `--num-runs`, `--seed`) and tests under `tests/`.

Artifact layout produced at runtime:

```
data/experiments/
├── <variant>/                          # experiment_id = variant name
│   ├── runs_manifest.json              # run_index -> run_id, output_dir, seed, config_hash
│   ├── latest -> run_<run_id>/         # pointer to most recent run
│   └── run_<run_id>/                   # from RunContext.create
│       ├── events.jsonl                # EventLogger
│       ├── result.json
│       ├── metrics.json                # includes config_hash, seed, run_index
│       ├── reproducibility.json        # seed, base_seed, run_index, config_hash, temperature
│       └── environment.json            # Python + package versions
└── suites/
    └── run_<suite_run_id>/
        ├── suite_manifest.json         # per-variant run refs, base_seed, num_runs
        └── comparison.json             # mean/std per variant per metric
```

---

## 9. Reproducibility verification procedure

Given two completed runs (same variant, task, instance):

1. Confirm `config_hash` is identical (same agent configs, prompts, experiment config).
2. Confirm `seed` is identical per run (or that the base seed + run_index derivation matches).
3. Confirm `environment.json` fingerprints match (note package-version drift as a caveat).
4. Re-run variant A with the same base seed and compare:
   - `result.json` `answer` equality (exact match expected with temperature=0; provider-level drift allowed as documented caveat).
   - `metrics.json`: token counts exactly equal; `total_cost_usd` within a small relative tolerance (provider pricing rounding); `model_calls`/`tool_calls` exactly equal; durations within a loose tolerance (wall-clock noise).

A helper `verify_reproducibility(run_a, run_b, ...)` in `reproducibility.py` performs steps 1–4 and returns a structured pass/fail report rather than raising, so it can be used in CI or test suites.

---

## 10. Open questions / risks

- **LangGraph multi-agent construction details:** `agents.py` builds one `CompiledStateGraph` per agent via `create_agent`; composing them into a parent `StateGraph` over `AgentState` needs a node-per-agent design (not specified here).
- **Provider-level determinism:** temperature=0 reduces but does not eliminate LLM variance; verification uses tolerances, not strict equality, for cost/durations.
- **`run_id` uuid vs deterministic paths:** paths remain uuid-based for collision safety; determinism is provided through manifests and config_hash-based lookup.
- **Whether `save_report` should also emit a `Report` for the comparison:** decided against — `reporting/schemas.py` describes research documents; experiment metrics use the new `experiments/schemas.py`.
