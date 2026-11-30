# Suite Comparison: Find counterarguments matching arguments in the reference text

- **Instance:** default
- **Base seed:** 2957440889
- **Runs per variant:** 1
- **Metric match mode:** fuzzy
- **Golden dataset version:** 1.0.0
- **Golden dataset path:** /home/igor/agentic-baseline/data/golden_dataset/argument-annotations.json

## Variants

### specific-baseline

- **Config hash:** 74d58d65e06884e26b59090235d63f927edc97a9dda9c661bc4291eda6ba901f
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.3913 | — | 0.3913 | 0.3913 |
| argument_level_precision | 1 | 0.5625 | — | 0.5625 | 0.5625 |
| argument_level_recall | 1 | 0.5625 | — | 0.5625 | 0.5625 |
| argument_level_f1 | 1 | 0.5625 | — | 0.5625 | 0.5625 |
| pair_level_precision | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_recall | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_f1 | 1 | 0.0000 | — | 0.0000 | 0.0000 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 16.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 9.0000 |
| predicted_pairs | 13.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 0.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 27,858.8781 | — | 27,858.8781 | 27,858.8781 |
| agent_execution_duration_ms | 1 | 27,812.0477 | — | 27,812.0477 | 27,812.0477 |
| model_calls | 1 | 7.0000 | — | 7.0000 | 7.0000 |
| tool_calls | 1 | 16.0000 | — | 16.0000 | 16.0000 |
| input_tokens | 1 | 42,250.0000 | — | 42,250.0000 | 42,250.0000 |
| output_tokens | 1 | 6,086.0000 | — | 6,086.0000 | 6,086.0000 |
| cache_read_tokens | 1 | 40,832.0000 | — | 40,832.0000 | 40,832.0000 |
| reasoning_tokens | 1 | 2,632.0000 | — | 2,632.0000 | 2,632.0000 |

## Rankings

Ranked by mean metric across successful runs only; variants with no successful runs are excluded.

### By total cost (ascending)

_No operational metrics available._

### By total duration (ascending)

1. specific-baseline — mean duration 27,858.8781 ms

## Rankings by quality

Ranked by mean benchmark score across successful runs only; higher is better and variants with no successful runs are excluded.

### By argument-level F1 (descending)

1. specific-baseline — mean argument-level F1 0.5625

### By pair-level F1 (descending)

1. specific-baseline — mean pair-level F1 0.0000

## Caveats

> Results are based on a small number of runs per variant (e.g., N=3). Mean and standard-deviation estimates are noisy, so rankings should be treated as indicative rather than conclusive.
