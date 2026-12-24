# Code Review Report: Contradictor Benchmark Agent Configs & Prompts

**Repository:** `/home/igor/agentic-baseline` (Python 3.13, uv, LangChain/LangGraph, Pydantic)  
**Reviewer:** Senior code reviewer (subagent)  
**Task:** Review of agent configuration YAML files and system prompt Markdown files for the Contradictor benchmark experiment (general-purpose + task-specific families).  
**Review type:** Review only — no files were modified.

---

## 1. Scope — Files Reviewed

### Reference (baseline) files — reviewed as the pattern to conform to
| # | File |
|---|------|
| 1 | `agent-configs/general-purpose.yaml` |
| 2 | `prompts/general-purpose.md` |

### General-purpose family (new) — 18 files
| # | Agent-config YAML | Prompt MD |
|---|-------------------|-----------|
| 1 | `agent-configs/general-purpose-argument-finder.yaml` | `prompts/general-purpose-argument-finder.md` |
| 2 | `agent-configs/general-purpose-argument-analyst.yaml` | `prompts/general-purpose-argument-analyst.md` |
| 3 | `agent-configs/general-purpose-claim-finder.yaml` | `prompts/general-purpose-claim-finder.md` |
| 4 | `agent-configs/general-purpose-evidence-matcher.yaml` | `prompts/general-purpose-evidence-matcher.md` |
| 5 | `agent-configs/general-purpose-framer.yaml` | `prompts/general-purpose-framer.md` |
| 6 | `agent-configs/general-purpose-stylist.yaml` | `prompts/general-purpose-stylist.md` |
| 7 | `agent-configs/general-purpose-finaliser.yaml` | `prompts/general-purpose-finaliser.md` |
| 8 | `agent-configs/general-purpose-argument-combiner.yaml` | `prompts/general-purpose-argument-combiner.md` |
| 9 | `agent-configs/general-purpose-deduplicator.yaml` | `prompts/general-purpose-deduplicator.md` |

**Count:** 9 agent-configs + 9 prompts = 18 files.

### Task-specific family (new) — 20 files
| # | Agent-config YAML | Prompt MD |
|---|-------------------|-----------|
| 1 | `agent-configs/task-specific.yaml` | `prompts/task-specific.md` |
| 2 | `agent-configs/task-specific-argument-finder.yaml` | `prompts/task-specific-argument-finder.md` |
| 3 | `agent-configs/task-specific-argument-analyst.yaml` | `prompts/task-specific-argument-analyst.md` |
| 4 | `agent-configs/task-specific-claim-finder.yaml` | `prompts/task-specific-claim-finder.md` |
| 5 | `agent-configs/task-specific-evidence-matcher.yaml` | `prompts/task-specific-evidence-matcher.md` |
| 6 | `agent-configs/task-specific-framer.yaml` | `prompts/task-specific-framer.md` |
| 7 | `agent-configs/task-specific-stylist.yaml` | `prompts/task-specific-stylist.md` |
| 8 | `agent-configs/task-specific-finaliser.yaml` | `prompts/task-specific-finaliser.md` |
| 9 | `agent-configs/task-specific-argument-combiner.yaml` | `prompts/task-specific-argument-combiner.md` |
| 10 | `agent-configs/task-specific-deduplicator.yaml` | `prompts/task-specific-deduplicator.md` |

**Count:** 10 agent-configs + 10 prompts = 20 files.

### Source files consulted for resolution checks
- `src/agentic_baseline/tools/api.py` — tool exports (`__all__`)
- `src/agentic_baseline/data_types.py` — `ArgumentAnalysisResult`, `ArgumentAnalysis`, `ArgumentAnalysisWithFrame`, `InterpretativeFrame`
- `src/agentic_baseline/reporting/schemas.py` — `Report`, `ReportArgument`, `ReportFinding`, `ReportSource`, `ArgumentRelation`, `RelationType`
- `src/agentic_baseline/agent_states.py` — `GeneralAgentState`
- `src/agentic_baseline/agents.py` — `load_agent_config`, `_resolve_tool_by_name`, `_resolve_agent_state_by_name`, `_resolve_response_format_by_name`

**Total new files reviewed: 38 (18 general-purpose + 20 task-specific). Plus 2 reference files.**

---

## 2. Issues Found

No HIGH or MEDIUM severity issues were found. The following LOW-severity observations are noted. None block the configs from loading or executing.

### LOW — L1: `response_format` field added to some YAMLs but absent from reference

**Severity:** Low  
**Type:** Conformance (structural extension, not an error)

The reference `agent-configs/general-purpose.yaml` does **not** define a `response_format` field. Several new configs add it:

| File | Line | `response_format` value |
|------|------|-------------------------|
| `agent-configs/general-purpose-argument-finder.yaml` | 8 | `ArgumentAnalysisResult` |
| `agent-configs/general-purpose-argument-analyst.yaml` | 6 | `ArgumentAnalysisResult` |
| `agent-configs/general-purpose-finaliser.yaml` | 8 | `Report` |
| `agent-configs/general-purpose-argument-combiner.yaml` | 6 | `ArgumentAnalysisResult` |
| `agent-configs/general-purpose-deduplicator.yaml` | 6 | `ArgumentAnalysisResult` |
| `agent-configs/task-specific.yaml` | 11 | `Report` |
| `agent-configs/task-specific-argument-finder.yaml` | 9 | `ArgumentAnalysisResult` |
| `agent-configs/task-specific-argument-analyst.yaml` | 7 | `ArgumentAnalysisResult` |
| `agent-configs/task-specific-finaliser.yaml` | 9 | `Report` |
| `agent-configs/task-specific-argument-combiner.yaml` | 7 | `ArgumentAnalysisResult` |
| `agent-configs/task-specific-deduplicator.yaml` | 7 | `ArgumentAnalysisResult` |

Four additional task-specific configs set it explicitly to `null`:

| File | Line | `response_format` value |
|------|------|-------------------------|
| `agent-configs/task-specific-claim-finder.yaml` | 9 | `null` |
| `agent-configs/task-specific-evidence-matcher.yaml` | 10 | `null` |
| `agent-configs/task-specific-framer.yaml` | 7 | `null` |
| `agent-configs/task-specific-stylist.yaml` | 7 | `null` |

**Assessment:** This is an intentional, supported extension. `AgentConfig.response_format` defaults to `None` (`src/agentic_baseline/data_types.py:19`), and `load_agent_config` resolves bare class names via `_resolve_response_format_by_name` (`src/agentic_baseline/agents.py:150`), wrapping them in `ProviderStrategy`. All values resolve to real classes (see L2). Not a defect, but a deviation from the reference's exact field set.

---

### LOW — L2: Prompt section structure differs from reference (consistent within new family)

**Severity:** Low  
**Type:** Conformance (section naming)

The reference `prompts/general-purpose.md` contains sections `# Role`, `# Argument Analysis`, `# Output` — it has **no** `# Task`, `# Tools`, or `# Constraints` sections.

All 19 new prompts use a richer, uniform section set: `# Role`, `# Task`, `# Tools`, `# Output format`, `# Constraints`. Every one of the 38 new prompt/config pairs contains all five sections (verified below in §4).

**Assessment:** The new prompts do not mirror the reference's section set exactly, but they are **fully consistent with each other** across both families. This is a deliberate enrichment for subagent prompts, not a defect.

---

### LOW — L3: Inconsistent `response_format` representation for "no structured output" roles

**Severity:** Low  
**Type:** Style consistency

For roles that require no structured output, the two families differ in YAML spelling:

- **general-purpose** claim-finder/evidence-matcher/framer/stylist: `response_format` field **omitted entirely** (resolves to `None` via `data.get("response_format")`).
- **task-specific** claim-finder/evidence-matcher/framer/stylist: `response_format: null` written **explicitly**.

Both resolve to `None` identically in `load_agent_config` (`_resolve_response_format_by_name` returns `None` for a `None` input; omitted key also yields `None` via `.get()`).

| File | Line | Form |
|------|------|------|
| `agent-configs/general-purpose-claim-finder.yaml` | — | omitted |
| `agent-configs/general-purpose-evidence-matcher.yaml` | — | omitted |
| `agent-configs/general-purpose-framer.yaml` | — | omitted |
| `agent-configs/general-purpose-stylist.yaml` | — | omitted |
| `agent-configs/task-specific-claim-finder.yaml` | 9 | `response_format: null` |
| `agent-configs/task-specific-evidence-matcher.yaml` | 10 | `response_format: null` |
| `agent-configs/task-specific-framer.yaml` | 7 | `response_format: null` |
| `agent-configs/task-specific-stylist.yaml` | 7 | `response_format: null` |

**Assessment:** Functionally equivalent, but stylistically inconsistent between families. Cosmetic only.

---

## 3. Confirmation of Conformance to Existing Patterns

Each criterion from the review charter was checked against the reference and the source code. All pass.

### Criterion 1 — Conformance to `general-purpose.yaml` format (PASS)

Reference format fields: `name`, `model_provider`, `model`, `reasoning_effort`, `tools`, `system_prompt_path`, `agent_state`.  
Reference defaults: `google` / `gemini-2.5-flash` / `medium` / `GeneralAgentState`.

All 19 new YAMLs define exactly these fields (plus optional `response_format` where applicable) and use the correct defaults:

- `model_provider: google` — all 19
- `model: gemini-2.5-flash` — all 19
- `reasoning_effort: medium` — all 19
- `agent_state: GeneralAgentState` — all 19
- `system_prompt_path: ./prompts/<name>.md` — all 19, paths match actual prompt files

### Criterion 2 — Tool resolution (PASS)

Exports of `src/agentic_baseline/tools/api.py` (`__all__`): `find_websites`, `access_website`, `search_documents`, `read_document`, `save_report`. `load_agent_config` resolves each tool name via `_resolve_tool_by_name` → `getattr(agentic_baseline.tools.api, <name>)` with a `BaseTool` isinstance check.

Every tool name appearing in the new YAMLs is one of these five exports; **no invalid tool names** were found. The same five names are used in the reference config, confirming they resolve at runtime.

### Criterion 3 — `response_format` consistency (PASS)

`_resolve_response_format_by_name` looks up the bare class name in `agentic_baseline.data_types` then `agentic_baseline.reporting.schemas`, wrapping it in `ProviderStrategy`.

Valid model names used:
- `ArgumentAnalysisResult` — defined in `data_types.py:59` ✓
- `Report` — defined in `reporting/schemas.py:95` ✓
- `null` / absent → `None` ✓

No response_format value references a nonexistent class. All 15 configs that set a structured format resolve to a real Pydantic model; all 4 configs that set `null` (and the 4 that omit it) resolve to `None`.

### Criterion 4 — `agent_state` (PASS)

All 19 new YAMLs + reference reference `GeneralAgentState`, which exists as a class in `src/agentic_baseline/agent_states.py:10`. `_resolve_agent_state_by_name` resolves it via `getattr(agentic_baseline.agent_states, "GeneralAgentState")` with a `type` check.

### Criterion 5 — Prompt sections (PASS)

All 19 new prompts contain the five sections `# Role`, `# Task`, `# Tools`, `# Output format`, `# Constraints`. Verified file-by-file during reading. (Note: they are consistent with each other; see L2 regarding difference from the reference's section set.)

### Criterion 6 — Counterargument style-matching (PASS)

**Constraint present:** "Counterarguments must match the rhetorical style of the argument they counter" (or equivalent) appears in all six relevant roles in **both** families:

| Role | general-purpose prompt line | task-specific prompt line |
|------|-----------------------------|---------------------------|
| argument-finder | 34 | 36 |
| argument-analyst | 32 | 31 |
| stylist | 28 | 25 |
| argument-combiner | 32 | 30 |
| deduplicator | 33 | 26 |
| finaliser | 39 | 41 |

(claim-finder, evidence-matcher, framer are not in the required set and correctly do not carry this constraint.)

**Stylist assesses/compares styles and ranks by similarity:**
- `prompts/general-purpose-stylist.md` Role: "assess the rhetorical style ... compare their styles, and rank arguments by stylistic similarity." Task steps 2–3 confirm comparison + ranking.
- `prompts/task-specific-stylist.md` Task step 3: "Compare the styles of paired arguments and counterarguments, and rank arguments by stylistic similarity..."

**Finaliser ensures COUNTERARGUES pairs have matching/compatible styles:**
- `prompts/general-purpose-finaliser.md` Task step 4: "When building argument--counterargument pairs (Report.relations of type COUNTERARGUES), ensure paired items have matching or compatible rhetorical styles; flag any mismatched pairs."
- `prompts/task-specific-finaliser.md` Task step 4: "When building argument--counterargument pairs (relations of type COUNTERARGUES), ensure the paired items have matching or compatible rhetorical styles..."

### Criterion 7 — Task-specific vs general-purpose differentiation (PASS)

**InterpretativeFrame codebook + Report schemas referenced explicitly in task-specific prompts:**
- `prompts/task-specific.md`: references `src/agentic_baseline/reporting/schemas.py` (ArgumentRelation), `src/agentic_baseline/data_types.py` (InterpretativeFrame codebook, 15 values listed), and the `Report` Pydantic schema with all fields.
- `prompts/task-specific-argument-analyst.md`: references `InterpretativeFrame` codebook in `data_types.py`, `ArgumentAnalysisResult`, `ArgumentAnalysisWithFrame`.
- `prompts/task-specific-framer.md`: references `InterpretativeFrame` codebook in `data_types.py`.
- `prompts/task-specific-finaliser.md`: references `Report` Pydantic schema in `reporting/schemas.py`.
- `prompts/task-specific-argument-finder.md`, `task-specific-argument-combiner.md`, `task-specific-deduplicator.md`: reference `ArgumentAnalysisResult` in `data_types.py`.

**Web tools excluded from task-specific:** `task-specific.yaml` tools are `search_documents`, `read_document`, `save_report` only — no `find_websites`/`access_website`. Every task-specific prompt states web access is disabled / do not use `find_websites` or `access_website`. ✓

**Custom-authored (no Golden Dataset content):** Prompts reference the local religion/science corpus (`data/documents/*.txt`), the InterpretativeFrame codebook, and the Report/ArgumentAnalysis schemas. They appear custom-authored for the Contradictor benchmark; no Golden Dataset material was identified. (This is an assessment by inspection; the project does not appear to ship a separate Golden Dataset in these files.)

### Criterion 8 — Tool assignments per role (PASS)

| Role | Expected | general-purpose YAML | task-specific YAML |
|------|----------|----------------------|--------------------|
| claim-finder | search_documents only | `search_documents` ✓ | `search_documents` ✓ |
| evidence-matcher | search_documents + read_document | `search_documents, read_document` ✓ | `search_documents, read_document` ✓ |
| argument-analyst | none | `[]` ✓ | `[]` ✓ |
| stylist | none | `[]` ✓ | `[]` ✓ |
| framer | none | `[]` ✓ | `[]` ✓ |
| finaliser | save_report | `save_report` ✓ | `save_report` ✓ |
| argument-finder | search_documents + read_document | `search_documents, read_document` ✓ | `search_documents, read_document` ✓ |
| argument-combiner | none | `[]` ✓ | `[]` ✓ |
| deduplicator | none | `[]` ✓ | `[]` ✓ |
| task-specific baseline | search_documents + read_document + save_report (no web) | n/a | `search_documents, read_document, save_report` ✓ |

---

## 4. Section Presence Matrix (all 19 new prompts)

Every prompt below contains `# Role`, `# Task`, `# Tools`, `# Output format`, `# Constraints` (✓ = present).

**General-purpose family:**
- argument-finder ✓ | argument-analyst ✓ | claim-finder ✓ | evidence-matcher ✓ | framer ✓ | stylist ✓ | finaliser ✓ | argument-combiner ✓ | deduplicator ✓

**Task-specific family:**
- task-specific (baseline) ✓ | argument-finder ✓ | argument-analyst ✓ | claim-finder ✓ | evidence-matcher ✓ | framer ✓ | stylist ✓ | finaliser ✓ | argument-combiner ✓ | deduplicator ✓

---

## 5. Recommendations

1. **(Low) Align `response_format` spelling.** Decide whether roles with no structured output should omit `response_format` (general-purpose style) or set it explicitly to `null` (task-specific style), and apply one convention across both families. Functionally identical; purely cosmetic.

2. **(Low) Document the `response_format` extension.** Since the reference `general-purpose.yaml` lacks `response_format` while most subagent configs include it, consider adding a brief note in `docs/agent-config-design.md` (or a config schema comment) explaining that `response_format` is an optional field defaulting to `None`, resolved by `load_agent_config` to a `ProviderStrategy`.

3. **(Low) Consider aligning prompt sections.** If strict mirroring of the reference prompt structure is desired, either add `# Task`, `# Tools`, `# Constraints` to `prompts/general-purpose.md`, or note in the design doc that subagent prompts intentionally use a richer five-section template. Current state is acceptable and internally consistent.

No changes are required for the configs to load, resolve tools, or produce structured output correctly.

---

## 6. Overall Verdict

**PASS**

All 38 new files (18 general-purpose + 20 task-specific) conform to the reference `general-purpose.yaml`/`general-purpose.md` pattern, all tool names resolve to exports of `src/agentic_baseline/tools/api.py`, all `response_format` values resolve to valid Pydantic models (`ArgumentAnalysisResult`, `Report`) or `None`, all configs reference the existing `GeneralAgentState`, all prompts contain the required sections, the counterargument style-matching constraint is present in all six relevant roles in both families, task-specific prompts correctly reference the InterpretativeFrame codebook and Report schemas while excluding web tools, and tool assignments match the specified per-role matrix.

No HIGH or MEDIUM issues. Three LOW observations (L1–L3) are cosmetic/structural and do not block execution.
