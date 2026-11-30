# Low-level workflow fix: retrieval before delegation and empty-report rejection

## Root cause

A `specific-low-level` run (`data/experiments/specific-low-level/run_a577f5d7-2415-453f-9737-dcc7568427d5`)
failed silently and was recorded as `ok` with a 0-argument report.

1. `_select_first_tool` pinned the `argument_finder` parent's first model call
   to its `claim-finder` subagent (`_FIRST_TOOL_SUFFIX["argument_finder"]`).
   The parent was therefore forced to delegate **before** it had retrieved any
   documents, so the subagent received a task with no document context.
2. The claim finder only had `search_documents`. With nothing to work from it
   issued single-word queries and looped: 172 tool calls in total.
3. The parent graph hit `GraphRecursionError — Recursion limit of 25`
   (`orchestrator.py` hardcoded `{"recursion_limit": 25}`). The finder node
   swallowed the exception and returned only `{"errors": [...]}`.
4. The finaliser then ran on empty state and persisted a report with zero
   arguments, but `status` remained `"ok"`, so the run looked successful.

## Changes

| File | Change |
| --- | --- |
| `src/agentic_baseline/workflow/delegation.py` | `RECURSION_LIMIT` raised 25 → 60. Added `SUBAGENT_MAX_TOOL_CALLS = 12` and `SUBAGENT_MAX_MODEL_CALLS = 12` runaway-loop guards (≤5 searches + ≤3 reads + 1 summary = 9 model calls; 12 leaves margin without permitting runaway looping). |
| `src/agentic_baseline/agents.py` | `build_agent` accepts optional `middleware_extra`; it is appended after the built-in force-first-tool middleware. Defaults unchanged. |
| `src/agentic_baseline/workflow/low_level.py` | `_select_first_tool` returns `search_documents` for `argument_finder` when that base tool is bound (retrieval before delegation); subagent suffix behaviour kept for the other roles and as fallback. Role-specific `_DELEGATION_MANDATES` replace the blanket mandate: the finder retrieves before delegating, the analyst must delegate styling/framing, and the finaliser assembles and saves the report itself. `_build_subagent_tools` installs `ModelCallLimitMiddleware` / `ToolCallLimitMiddleware` (`run_limit=12`, `exit_behavior="end"`). |
| `src/agentic_baseline/experiments/orchestrator.py` | Parent graph now invoked with `RECURSION_LIMIT` (imported constant, no hardcoded 25). Added `_validate_report_content`; a saved report with no arguments turns an `ok` run into `error` / `EmptyReport` before `result.json` and `metrics.json` are written. Arguments with no relations are valid. |
| `agent-configs/{task-specific,general-purpose}-claim-finder.yaml` | Added `read_document` after `search_documents`. |
| `prompts/{task-specific,general-purpose}-claim-finder.md` | `read_document` allowed and required for promising documents; hard budget of 5 searches and 3 reads; removed the "do not use `read_document`" contradiction; output keeps `document_id` + verbatim quote; benchmark style/rhetoric notes kept. |
| `tests/workflow/test_low_level.py` | First-tool selection (retrieval preference, fallback, analyst/finaliser unchanged), subagent limit middleware wiring, and call-limit headroom for a fully compliant 8-tool + summary run. |
| `tests/experiments/test_report_validation.py` | Empty arguments rejected; arguments with zero relations valid; valid / missing / unreadable reports; orchestrator status transition; `RECURSION_LIMIT >= 60` and no `"recursion_limit": 25` literal in `src/`. |

## New validation behaviour

`_validate_report_content(report_path) -> (bool, str | None)`:

| Condition | Result |
| --- | --- |
| missing path, unreadable file, invalid JSON, non-object JSON | `(False, "Report file is missing or unreadable.")` |
| `arguments` missing/empty | `(False, "Report contains no arguments.")` |
| `arguments` non-empty (with or without `relations`) | `(True, None)` |

In `run_decomposition_workflow`, after benchmark metrics are computed and
before any artifact is written: if `status == "ok"` and a report was saved and
validation fails, the run becomes `status="error"`,
`error_type="EmptyReport"`, `error=<message>`, and the message is appended to
`errors`. Both `result.json` and `metrics.json` therefore record the corrected
status/error. The `NONE` (single-agent) branch follows the same rule.

## Acceptance criteria

- `RECURSION_LIMIT >= 60`; no `"recursion_limit": 25` literal remains in `src/`.
- `_select_first_tool("argument_finder", [...])` returns `"search_documents"`;
  analyst → stylist and finaliser → deduplicator are unchanged.
- Delegated subagents are built with both call-limit middlewares, so a search
  loop ends instead of exhausting the parent's recursion budget.
- Claim finders can read documents, with a bounded search/read budget, and
  must report a `document_id` plus a verbatim quote per claim.
- A saved report with zero arguments can never be recorded as `ok`;
  metrics/result status and `error_type` reflect `EmptyReport`. A report with
  arguments but no relations is valid.
- Offline test suite (`tests/workflow tests/experiments tests/evaluation`)
  passes with no API calls.
