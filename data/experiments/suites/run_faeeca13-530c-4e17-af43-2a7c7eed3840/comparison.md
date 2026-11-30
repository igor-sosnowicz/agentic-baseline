# Suite Comparison: Find counterarguments matching arguments in the reference text

- **Instance:** default
- **Base seed:** 20261201
- **Runs per variant:** 1
- **Metric match mode:** fuzzy
- **Golden dataset version:** 1.0.0
- **Golden dataset path:** /home/igor/agentic-baseline/data/golden_dataset/argument-annotations.json

## Variants

### specific-low-level

- **Config hash:** 79ad6bbc76aeee26b51205e64695abf8a71cbceb6c9c30e3b40117e13c8a206e
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.8824 | — | 0.8824 | 0.8824 |
| argument_level_precision | 1 | 0.9375 | — | 0.9375 | 0.9375 |
| argument_level_recall | 1 | 0.9375 | — | 0.9375 | 0.9375 |
| argument_level_f1 | 1 | 0.9375 | — | 0.9375 | 0.9375 |
| pair_level_precision | 1 | 0.5714 | — | 0.5714 | 0.5714 |
| pair_level_recall | 1 | 0.3077 | — | 0.3077 | 0.3077 |
| pair_level_f1 | 1 | 0.4000 | — | 0.4000 | 0.4000 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 16.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 15.0000 |
| predicted_pairs | 7.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 4.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 201,773.8864 | — | 201,773.8864 | 201,773.8864 |
| agent_execution_duration_ms | 1 | 201,606.6779 | — | 201,606.6779 | 201,606.6779 |
| model_calls | 1 | 37.0000 | — | 37.0000 | 37.0000 |
| tool_calls | 1 | 45.0000 | — | 45.0000 | 45.0000 |
| input_tokens | 1 | 160,088.0000 | — | 160,088.0000 | 160,088.0000 |
| output_tokens | 1 | 67,165.0000 | — | 67,165.0000 | 67,165.0000 |
| reasoning_tokens | 1 | 31,164.0000 | — | 31,164.0000 | 31,164.0000 |

## Rankings

Ranked by mean metric across successful runs only; variants with no successful runs are excluded.

### By total cost (ascending)

_No operational metrics available._

### By total duration (ascending)

1. specific-low-level — mean duration 201,773.8864 ms

## Rankings by quality

Ranked by mean benchmark score across successful runs only; higher is better and variants with no successful runs are excluded.

### By argument-level F1 (descending)

1. specific-low-level — mean argument-level F1 0.9375

### By pair-level F1 (descending)

1. specific-low-level — mean pair-level F1 0.4000

## Caveats

> Results are based on a small number of runs per variant (e.g., N=3). Mean and standard-deviation estimates are noisy, so rankings should be treated as indicative rather than conclusive.
