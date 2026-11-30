# Suite Comparison: Find counterarguments matching arguments in the reference text

- **Instance:** default
- **Base seed:** None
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
|---|---|---|:---:|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.5500 | — | 0.5500 | 0.5500 |
| argument_level_precision | 1 | 0.7333 | — | 0.7333 | 0.7333 |
| argument_level_recall | 1 | 0.6875 | — | 0.6875 | 0.6875 |
| argument_level_f1 | 1 | 0.7097 | — | 0.7097 | 0.7097 |
| pair_level_precision | 1 | 0.3529 | — | 0.3529 | 0.3529 |
| pair_level_recall | 1 | 0.4615 | — | 0.4615 | 0.4615 |
| pair_level_f1 | 1 | 0.4000 | — | 0.4000 | 0.4000 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 15.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 11.0000 |
| predicted_pairs | 17.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 6.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|:---:|
| total_duration_ms | 1 | 114,509.7880 | — | 114,509.7880 | 114,509.7880 |
| agent_execution_duration_ms | 1 | 114,147.7254 | — | 114,147.7254 | 114,147.7254 |
| model_calls | 1 | 28.0000 | — | 28.0000 | 28.0000 |
| tool_calls | 1 | 32.0000 | — | 32.0000 | 32.0000 |
| input_tokens | 1 | 85,992.0000 | — | 85,992.0000 | 85,992.0000 |
| output_tokens | 1 | 36,518.0000 | — | 36,518.0000 | 36,518.0000 |
| reasoning_tokens | 1 | 21,511.0000 | — | 21,511.0000 | 21,511.0000 |

## Rankings

Ranked by mean metric across successful runs only; variants with no successful runs are excluded.

### By total cost (ascending)

_No variant with successful runs._

### By total duration (ascending)

1. specific-low-level — mean duration 114,509.7880 ms

## Rankings by quality

Ranked by mean benchmark score across successful runs only; higher is better and variants with no successful runs are excluded.

### By argument-level F1 (descending)

1. specific-low-level — mean argument-level F1 0.7097

### By pair-level F1 (descending)

1. specific-low-level — mean pair-level F1 0.4000

## Caveats

> Results are based on a small number of runs per variant (e.g., N=3). Mean and standard-deviation estimates are noisy, so rankings should be treated as indicative rather than conclusive.
