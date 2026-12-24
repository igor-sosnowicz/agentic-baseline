# Suite Comparison: Find counterarguments matching arguments in the reference text

- **Instance:** default
- **Base seed:** 20261202
- **Runs per variant:** 1
- **Metric match mode:** fuzzy
- **Golden dataset version:** 1.0.0
- **Golden dataset path:** /home/igor/agentic-baseline/data/golden_dataset/argument-annotations.json

## Variants

### general-baseline

- **Config hash:** f9b79fb512759897978d31229d957b04818c2e4ba88c78755b7e070dc47bd760
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.5238 | — | 0.5238 | 0.5238 |
| argument_level_precision | 1 | 0.6875 | — | 0.6875 | 0.6875 |
| argument_level_recall | 1 | 0.6875 | — | 0.6875 | 0.6875 |
| argument_level_f1 | 1 | 0.6875 | — | 0.6875 | 0.6875 |
| pair_level_precision | 1 | 0.4615 | — | 0.4615 | 0.4615 |
| pair_level_recall | 1 | 0.4615 | — | 0.4615 | 0.4615 |
| pair_level_f1 | 1 | 0.4615 | — | 0.4615 | 0.4615 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 16.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 11.0000 |
| predicted_pairs | 13.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 6.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 47,490.4409 | — | 47,490.4409 | 47,490.4409 |
| agent_execution_duration_ms | 1 | 47,444.5261 | — | 47,444.5261 | 47,444.5261 |
| model_calls | 1 | 10.0000 | — | 10.0000 | 10.0000 |
| tool_calls | 1 | 23.0000 | — | 23.0000 | 23.0000 |
| input_tokens | 1 | 61,151.0000 | — | 61,151.0000 | 61,151.0000 |
| output_tokens | 1 | 8,976.0000 | — | 8,976.0000 | 8,976.0000 |
| reasoning_tokens | 1 | 1,608.0000 | — | 1,608.0000 | 1,608.0000 |

### general-high-level

- **Config hash:** f3d4ca2b3c5cbcb8cd9d2b0983ac3e9f5137d7b751e3b345038969aba36f91cb
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.1429 | — | 0.1429 | 0.1429 |
| argument_level_precision | 1 | 0.3750 | — | 0.3750 | 0.3750 |
| argument_level_recall | 1 | 0.1875 | — | 0.1875 | 0.1875 |
| argument_level_f1 | 1 | 0.2500 | — | 0.2500 | 0.2500 |
| pair_level_precision | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_recall | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_f1 | 1 | 0.0000 | — | 0.0000 | 0.0000 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 8.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 3.0000 |
| predicted_pairs | 0.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 0.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 65,854.6356 | — | 65,854.6356 | 65,854.6356 |
| agent_execution_duration_ms | 1 | 65,792.9433 | — | 65,792.9433 | 65,792.9433 |
| model_calls | 1 | 7.0000 | — | 7.0000 | 7.0000 |
| tool_calls | 1 | 17.0000 | — | 17.0000 | 17.0000 |
| input_tokens | 1 | 24,934.0000 | — | 24,934.0000 | 24,934.0000 |
| output_tokens | 1 | 11,864.0000 | — | 11,864.0000 | 11,864.0000 |
| reasoning_tokens | 1 | 7,132.0000 | — | 7,132.0000 | 7,132.0000 |

### general-low-level

- **Config hash:** 0cc42390e6680bb4462c4f14b70b16d87c87d2f714b2864c043270c4d45771fb
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.5000 | — | 0.5000 | 0.5000 |
| argument_level_precision | 1 | 1.0000 | — | 1.0000 | 1.0000 |
| argument_level_recall | 1 | 0.5000 | — | 0.5000 | 0.5000 |
| argument_level_f1 | 1 | 0.6667 | — | 0.6667 | 0.6667 |
| pair_level_precision | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_recall | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_f1 | 1 | 0.0000 | — | 0.0000 | 0.0000 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 8.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 8.0000 |
| predicted_pairs | 0.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 0.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 183,944.9348 | — | 183,944.9348 | 183,944.9348 |
| agent_execution_duration_ms | 1 | 183,795.4589 | — | 183,795.4589 | 183,795.4589 |
| model_calls | 1 | 29.0000 | — | 29.0000 | 29.0000 |
| tool_calls | 1 | 25.0000 | — | 25.0000 | 25.0000 |
| input_tokens | 1 | 114,149.0000 | — | 114,149.0000 | 114,149.0000 |
| output_tokens | 1 | 55,514.0000 | — | 55,514.0000 | 55,514.0000 |
| reasoning_tokens | 1 | 28,982.0000 | — | 28,982.0000 | 28,982.0000 |

### specific-baseline

- **Config hash:** af0a0f4129c51635e2c01215d8169e5a204c51d923014fd6b4b0f82cb4e47fcf
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.6842 | — | 0.6842 | 0.6842 |
| argument_level_precision | 1 | 0.8125 | — | 0.8125 | 0.8125 |
| argument_level_recall | 1 | 0.8125 | — | 0.8125 | 0.8125 |
| argument_level_f1 | 1 | 0.8125 | — | 0.8125 | 0.8125 |
| pair_level_precision | 1 | 0.4615 | — | 0.4615 | 0.4615 |
| pair_level_recall | 1 | 0.4615 | — | 0.4615 | 0.4615 |
| pair_level_f1 | 1 | 0.4615 | — | 0.4615 | 0.4615 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 16.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 13.0000 |
| predicted_pairs | 13.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 6.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 23,649.4802 | — | 23,649.4802 | 23,649.4802 |
| agent_execution_duration_ms | 1 | 23,626.8822 | — | 23,626.8822 | 23,626.8822 |
| model_calls | 1 | 7.0000 | — | 7.0000 | 7.0000 |
| tool_calls | 1 | 17.0000 | — | 17.0000 | 17.0000 |
| input_tokens | 1 | 40,923.0000 | — | 40,923.0000 | 40,923.0000 |
| output_tokens | 1 | 4,367.0000 | — | 4,367.0000 | 4,367.0000 |
| reasoning_tokens | 1 | 998.0000 | — | 998.0000 | 998.0000 |

### specific-high-level

- **Config hash:** bbf18a50d155e9e23d2e0c3733dbc2e97504eab12bbbff73ee47e1f18880ba52
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.5263 | — | 0.5263 | 0.5263 |
| argument_level_precision | 1 | 0.7692 | — | 0.7692 | 0.7692 |
| argument_level_recall | 1 | 0.6250 | — | 0.6250 | 0.6250 |
| argument_level_f1 | 1 | 0.6897 | — | 0.6897 | 0.6897 |
| pair_level_precision | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_recall | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_f1 | 1 | 0.0000 | — | 0.0000 | 0.0000 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 13.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 10.0000 |
| predicted_pairs | 14.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 0.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 59,547.6910 | — | 59,547.6910 | 59,547.6910 |
| agent_execution_duration_ms | 1 | 59,465.5436 | — | 59,465.5436 | 59,465.5436 |
| model_calls | 1 | 12.0000 | — | 12.0000 | 12.0000 |
| tool_calls | 1 | 32.0000 | — | 32.0000 | 32.0000 |
| input_tokens | 1 | 39,994.0000 | — | 39,994.0000 | 39,994.0000 |
| output_tokens | 1 | 10,147.0000 | — | 10,147.0000 | 10,147.0000 |
| reasoning_tokens | 1 | 5,228.0000 | — | 5,228.0000 | 5,228.0000 |

### specific-low-level

- **Config hash:** 79ad6bbc76aeee26b51205e64695abf8a71cbceb6c9c30e3b40117e13c8a206e
- **Runs:** 1 (succeeded: 1, failed: 0)
- **Success rate:** 100.0%  | **Failure rate:** 0.0%

**Benchmark quality**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| IoU_for_argument_extraction | 1 | 0.2174 | — | 0.2174 | 0.2174 |
| argument_level_precision | 1 | 0.4167 | — | 0.4167 | 0.4167 |
| argument_level_recall | 1 | 0.3125 | — | 0.3125 | 0.3125 |
| argument_level_f1 | 1 | 0.3571 | — | 0.3571 | 0.3571 |
| pair_level_precision | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_recall | 1 | 0.0000 | — | 0.0000 | 0.0000 |
| pair_level_f1 | 1 | 0.0000 | — | 0.0000 | 0.0000 |

**Benchmark diagnostics (mean counts)**

| Diagnostic | Mean |
|---|---:|
| predicted_arguments | 12.0000 |
| golden_arguments | 16.0000 |
| matched_arguments | 5.0000 |
| predicted_pairs | 4.0000 |
| golden_pairs | 13.0000 |
| matched_pairs | 0.0000 |

**Operational metrics**

| Metric | Count | Mean | Std | Min | Max |
|---|---|---|:---:|:---:|:---:|
| total_duration_ms | 1 | 178,716.7703 | — | 178,716.7703 | 178,716.7703 |
| agent_execution_duration_ms | 1 | 178,556.9806 | — | 178,556.9806 | 178,556.9806 |
| model_calls | 1 | 35.0000 | — | 35.0000 | 35.0000 |
| tool_calls | 1 | 36.0000 | — | 36.0000 | 36.0000 |
| input_tokens | 1 | 127,988.0000 | — | 127,988.0000 | 127,988.0000 |
| output_tokens | 1 | 51,359.0000 | — | 51,359.0000 | 51,359.0000 |
| reasoning_tokens | 1 | 28,369.0000 | — | 28,369.0000 | 28,369.0000 |

## Rankings

Ranked by mean metric across successful runs only; variants with no successful runs are excluded.

### By total cost (ascending)

_No operational metrics available._

### By total duration (ascending)

1. specific-baseline — mean duration 23,649.4802 ms
2. general-baseline — mean duration 47,490.4409 ms
3. specific-high-level — mean duration 59,547.6910 ms
4. general-high-level — mean duration 65,854.6356 ms
5. specific-low-level — mean duration 178,716.7703 ms
6. general-low-level — mean duration 183,944.9348 ms

## Rankings by quality

Ranked by mean benchmark score across successful runs only; higher is better and variants with no successful runs are excluded.

### By argument-level F1 (descending)

1. specific-baseline — mean argument-level F1 0.8125
2. specific-high-level — mean argument-level F1 0.6897
3. general-baseline — mean argument-level F1 0.6875
4. general-low-level — mean argument-level F1 0.6667
5. specific-low-level — mean argument-level F1 0.3571
6. general-high-level — mean argument-level F1 0.2500

### By pair-level F1 (descending)

1. general-baseline — mean pair-level F1 0.4615
2. specific-baseline — mean pair-level F1 0.4615
3. general-high-level — mean pair-level F1 0.0000
4. general-low-level — mean pair-level F1 0.0000
5. specific-high-level — mean pair-level F1 0.0000
6. specific-low-level — mean pair-level F1 0.0000

## Caveats

> Results are based on a small number of runs per variant (e.g., N=3). Mean and standard-deviation estimates are noisy, so rankings should be treated as indicative rather than conclusive.
