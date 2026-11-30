# Benchmark validity policy

This document defines what counts as a valid Contradictor benchmark run. It is
the reference for the orchestrator report gate and for prompt instructions, so
a run that produces no usable arguments is never presented as a success.

## Contradictor task success criteria

- **Zero arguments = failed run.** A persisted report with an empty
  `arguments` list is a failed run, recorded with
  `status="error"` and `error_type="EmptyReport"`. An empty report is never a
  successful benchmark result, even if it has findings or a summary.
- **Arguments with zero relations = valid run.** A report that contains at
  least one argument but no `relations` is valid and is recorded as `ok`. It
  simply scores 0 on the pair-based metrics (for example, counterargument and
  relation matching), because there are no argument pairs to score.
- **In-memory-only reports are not success.** A `final_report` value that was
  never persisted with `save_report` does not satisfy the benchmark. The run is
  a failure (`error_type="MissingReport"`) unless a report file was written and
  can be read.
- **Real node exceptions yield `NodeError`.** Any exception caught by a
  workflow node is recorded in the state's `errors` channel. The orchestrator
  turns a non-empty `errors` list into `status="error"` with
  `error_type="NodeError"`. The `errors` channel is reserved for caught
  exceptions: it must never contain an agent's normal final answer.

## `tool_choice="required"` release

`tool_choice="required"` (or a pinned `first_tool`) is intentionally applied
only to the first model call and released once a tool result exists. This lets
the agent produce its final answer instead of being forced to call a tool
forever. The release is deliberate behaviour, not a defect.
