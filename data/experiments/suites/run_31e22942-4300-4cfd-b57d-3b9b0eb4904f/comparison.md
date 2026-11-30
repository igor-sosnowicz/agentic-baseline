# Suite Comparison: Find counterarguments matching arguments in the reference text

- **Instance:** default
- **Base seed:** 20261130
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
| total_duration_ms | 1 | 29,763.7285 | — | 29,763.7285 | 29,763.7285 |
| agent_execution_duration_ms | 1 | 29,718.7795 | — | 29,718.7795 | 29,718.7795 |
| model_calls | 1 | 10.0000 | — | 10.0000 | 10.0000 |
| tool_calls | 1 | 23.0000 | — | 23.0000 | 23.0000 |
| input_tokens | 1 | 47,494.0000 | — | 47,494.0000 | 47,494.0000 |
| output_tokens | 1 | 5,225.0000 | — | 5,225.0000 | 5,225.0000 |
| cache_read_tokens | 1 | 44,928.0000 | — | 44,928.0000 | 44,928.0000 |
| reasoning_tokens | 1 | 1,072.0000 | — | 1,072.0000 | 1,072.0000 |

### general-high-level

- **Config hash:** f3d4ca2b3c5cbcb8cd9d2b0983ac3e9f5137d7b751e3b345038969aba36f91cb
- **Runs:** 1 (succeeded: 0, failed: 1)
- **Success rate:** 0.0%  | **Failure rate:** 100.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|

### general-low-level

- **Config hash:** 0cc42390e6680bb4462c4f14b70b16d87c87d2f714b2864c043270c4d45771fb
- **Runs:** 1 (succeeded: 0, failed: 1)
- **Success rate:** 0.0%  | **Failure rate:** 100.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|

### specific-baseline

- **Config hash:** 74d58d65e06884e26b59090235d63f927edc97a9dda9c661bc4291eda6ba901f
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.4091 | — | 0.4091 | 0.4091 |
| argument_level_precision | 1 | 0.6000 | — | 0.6000 | 0.6000 |
| argument_level_recall | 1 | 0.5625 | — | 0.5625 | 0.5625 |
| argument_level_f1 | 1 | 0.5806 | — | 0.5806 | 0.5806 |
| pair_level_precision | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_recall | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_f1 | 1 | 0.0000 | — | 0.0000 | 0.0000 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 15.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 9.0000 |
| predicted_pairs | 17.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 0.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 24,010.3386 | — | 24,010.3386 | 24,010.3386 |
| agent_execution_duration_ms | 1 | 23,991.5766 | — | 23,991.5766 | 23,991.5766 |
| model_calls | 1 | 7.0000 | — | 7.0000 | 7.0000 |
| tool_calls | 1 | 17.0000 | — | 17.0000 | 17.0000 |
| input_tokens | 1 | 41,826.0000 | — | 41,826.0000 | 41,826.0000 |
| output_tokens | 1 | 5,626.0000 | — | 5,626.0000 | 5,626.0000 |
| cache_read_tokens | 1 | 40,576.0000 | — | 40,576.0000 | 40,576.0000 |
| reasoning_tokens | 1 | 1,869.0000 | — | 1,869.0000 | 1,869.0000 |

### specific-high-level

- **Config hash:** bbf18a50d155e9e23d2e0c3733dbc2e97504eab12bbbff73ee47e1f18880ba52
- **Runs:** 1 (succeeded: 0, failed: 1)
- **Success rate:** 0.0%  | **Failure rate:** 100.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|

### specific-low-level

- **Config hash:** 79ad6bbc76aeee26b51205e64695abf8a71cbceb6c9c30e3b40117e13c8a206e
- **Runs:** 1 (succeeded: 0, failed: 1)
- **Success rate:** 0.0%  | **Failure rate:** 100.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|

## Rankings

Ranked by mean metric across successful runs only; variants with no successful runs are excluded.

### By total cost (ascending)

_No operational metrics available._

### By total duration (ascending)

1. specific-baseline — mean duration 24,010.3386 ms
2. general-baseline — mean duration 29,763.7285 ms

## Rankings by quality

Ranked by mean benchmark score across successful runs only; higher is better and variants with no successful runs are excluded.

### By argument-level F1 (descending)

1. specific-baseline — mean argument-level F1 0.5806
2. general-baseline — mean argument-level F1 0.5625

### By pair-level F1 (descending)

1. general-baseline — mean pair-level F1 0.0000
2. specific-baseline — mean pair-level F1 0.0000

## Caveats

> Results are based on a small number of runs per variant (e.g., N=3). Mean and standard-deviation estimates are noisy, so rankings should be treated as indicative rather than conclusive.
