# Suite Comparison: Find counterarguments matching arguments in the reference text

- **Instance:** default
- **Base seed:** 2251609729
- **Runs per variant:** 1
- **Metric match mode:** fuzzy
- **Golden dataset version:** 1.0.0
- **Golden dataset path:** /home/igor/agentic-baseline/data/golden_dataset/argument-annotations.json

## Variants

### general-baseline

- **Config hash:** a22e831e455f64afddc78816b698aac8fddb2e2ce6765ef6b84b10ab3eee93d5
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.8824 | — | 0.8824 | 0.8824 |
| argument_level_precision | 1 | 0.9375 | — | 0.9375 | 0.9375 |
| argument_level_recall | 1 | 0.9375 | — | 0.9375 | 0.9375 |
| argument_level_f1 | 1 | 0.9375 | — | 0.9375 | 0.9375 |
| pair_level_precision | 1 | 0.7692 | — | 0.7692 | 0.7692 |
| pair_level_recall | 1 | 0.7692 | — | 0.7692 | 0.7692 |
| pair_level_f1 | 1 | 0.7692 | — | 0.7692 | 0.7692 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 16.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 15.0000 |
| predicted_pairs | 13.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 10.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 32,036.0114 | — | 32,036.0114 | 32,036.0114 |
| agent_execution_duration_ms | 1 | 31,987.6891 | — | 31,987.6891 | 31,987.6891 |
| model_calls | 1 | 9.0000 | — | 9.0000 | 9.0000 |
| tool_calls | 1 | 20.0000 | — | 20.0000 | 20.0000 |
| input_tokens | 1 | 42,493.0000 | — | 42,493.0000 | 42,493.0000 |
| output_tokens | 1 | 5,440.0000 | — | 5,440.0000 | 5,440.0000 |
| cache_read_tokens | 1 | 40,192.0000 | — | 40,192.0000 | 40,192.0000 |
| reasoning_tokens | 1 | 1,024.0000 | — | 1,024.0000 | 1,024.0000 |

## Rankings

Ranked by mean metric across successful runs only; variants with no successful runs are excluded.

### By total cost (ascending)

_No operational metrics available._

### By total duration (ascending)

1. general-baseline — mean duration 32,036.0114 ms

## Rankings by quality

Ranked by mean benchmark score across successful runs only; higher is better and variants with no successful runs are excluded.

### By argument-level F1 (descending)

1. general-baseline — mean argument-level F1 0.9375

### By pair-level F1 (descending)

1. general-baseline — mean pair-level F1 0.7692

## Caveats

> Results are based on a small number of runs per variant (e.g., N=3). Mean and standard-deviation estimates are noisy, so rankings should be treated as indicative rather than conclusive.
