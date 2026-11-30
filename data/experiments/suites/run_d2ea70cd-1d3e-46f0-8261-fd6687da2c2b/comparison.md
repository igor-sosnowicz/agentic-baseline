# Suite Comparison: Find counterarguments matching arguments in the reference text

- **Instance:** default
- **Base seed:** 20261201
- **Runs per variant:** 1
- **Metric match mode:** fuzzy
- **Golden dataset version:** 1.0.0
- **Golden dataset path:** /home/igor/agentic-baseline/data/golden_dataset/argument-annotations.json

## Variants

### general-high-level

- **Config hash:** f3d4ca2b3c5cbcb8cd9d2b0983ac3e9f5137d7b751e3b345038969aba36f91cb
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.1905 | — | 0.1905 | 0.1905 |
| argument_level_precision | 1 | 0.4444 | — | 0.4444 | 0.4444 |
| argument_level_recall | 1 | 0.2500 | — | 0.2500 | 0.2500 |
| argument_level_f1 | 1 | 0.3200 | — | 0.3200 | 0.3200 |
| pair_level_precision | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_recall | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_f1 | 1 | 0.0000 | — | 0.0000 | 0.0000 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 9.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 4.0000 |
| predicted_pairs | 5.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 0.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 70,221.3046 | — | 70,221.3046 | 70,221.3046 |
| agent_execution_duration_ms | 1 | 70,137.0944 | — | 70,137.0944 | 70,137.0944 |
| model_calls | 1 | 7.0000 | — | 7.0000 | 7.0000 |
| tool_calls | 1 | 17.0000 | — | 17.0000 | 17.0000 |
| input_tokens | 1 | 25,896.0000 | — | 25,896.0000 | 25,896.0000 |
| output_tokens | 1 | 13,484.0000 | — | 13,484.0000 | 13,484.0000 |
| reasoning_tokens | 1 | 9,124.0000 | — | 9,124.0000 | 9,124.0000 |

## Rankings

Ranked by mean metric across successful runs only; variants with no successful runs are excluded.

### By total cost (ascending)

_No operational metrics available._

### By total duration (ascending)

1. general-high-level — mean duration 70,221.3046 ms

## Rankings by quality

Ranked by mean benchmark score across successful runs only; higher is better and variants with no successful runs are excluded.

### By argument-level F1 (descending)

1. general-high-level — mean argument-level F1 0.3200

### By pair-level F1 (descending)

1. general-high-level — mean pair-level F1 0.0000

## Caveats

> Results are based on a small number of runs per variant (e.g., N=3). Mean and standard-deviation estimates are noisy, so rankings should be treated as indicative rather than conclusive.
