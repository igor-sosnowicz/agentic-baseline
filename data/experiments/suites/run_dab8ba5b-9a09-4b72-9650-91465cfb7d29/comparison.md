# Suite Comparison: Find counterarguments matching arguments in the reference text

- **Instance:** default
- **Base seed:** None
- **Runs per variant:** 1
- **Metric match mode:** fuzzy
- **Golden dataset version:** 1.0.0
- **Golden dataset path:** /home/igor/agentic-baseline/data/golden_dataset/argument-annotations.json

## Variants

### general-low-level

- **Config hash:** 0cc42390e6680bb4462c4f14b70b16d87c87d2f714b2864c043270c4d45771fb
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.3810 | — | 0.3810 | 0.3810 |
| argument_level_precision | 1 | 0.6154 | — | 0.6154 | 0.6154 |
| argument_level_recall | 1 | 0.5000 | — | 0.5000 | 0.5000 |
| argument_level_f1 | 1 | 0.5517 | — | 0.5517 | 0.5517 |
| pair_level_precision | 1 | 0.5000 | — | 0.5000 | 0.5000 |
| pair_level_recall | 1 | 0.1538 | — | 0.1538 | 0.1538 |
| pair_level_f1 | 1 | 0.2353 | — | 0.2353 | 0.2353 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 13.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 8.0000 |
| predicted_pairs | 4.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 2.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|:---:|
| total_duration_ms | 1 | 191,601.0321 | — | 191,601.0321 | 191,601.0321 |
| agent_execution_duration_ms | 1 | 191,246.8761 | — | 191,246.8761 | 191,246.8761 |
| model_calls | 1 | 55.0000 | — | 55.0000 | 55.0000 |
| tool_calls | 1 | 53.0000 | — | 53.0000 | 53.0000 |
| input_tokens | 1 | 165,335.0000 | — | 165,335.0000 | 165,335.0000 |
| output_tokens | 1 | 62,113.0000 | — | 62,113.0000 | 62,113.0000 |
| reasoning_tokens | 1 | 30,965.0000 | — | 30,965.0000 | 30,965.0000 |

## Rankings

Ranked by mean metric across successful runs only; variants with no successful runs are excluded.

### By total cost (ascending)

_No variant with successful runs._

### By total duration (ascending)

1. general-low-level — mean duration 191,601.0321 ms

## Rankings by quality

Ranked by mean benchmark score across successful runs only; higher is better and variants with no successful runs are excluded.

### By argument-level F1 (descending)

1. general-low-level — mean argument-level F1 0.5517

### By pair-level F1 (descending)

1. general-low-level — mean pair-level F1 0.2353

## Caveats

> Results are based on a small number of runs per variant (e.g., N=3). Mean and standard-deviation estimates are noisy, so rankings should be treated as indicative rather than conclusive.
