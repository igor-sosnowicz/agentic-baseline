# Code Review Report — `src/agentic_baseline/main.py` (CLI updates for Contradictor benchmark suite)

**Reviewer:** senior code reviewer (subagent)
**Repository:** /home/igor/agentic-baseline
**File reviewed:** `src/agentic_baseline/main.py` (modified)
**Reference:** `src/agentic_baseline/experiments/orchestrator.py` (`VARIANT_REGISTRY`, `run_experiment_suite`)
**Scope:** Review only — no files modified.

---

## 1. Summary of changes

The diff (`git diff HEAD -- src/agentic_baseline/main.py`) shows the CLI was extended to support the Contradictor benchmark experiment suite while retaining the original single-run baseline path.

**Added imports** (lines 8–11):
- `VARIANT_REGISTRY` and `run_experiment_suite` from `agentic_baseline.experiments.orchestrator`
- `run_baseline` remains imported from `agentic_baseline.experiments.runner` (line 12)
- `Path` imported from `pathlib` (line 3) for the comparison-report path

**`async_main`** now branches three ways:
1. `--list-variants` → prints each registered variant name and returns (lines 18–21).
2. `--variants` is not `None` → runs `run_experiment_suite(...)` and logs per-variant results plus the comparison report path (lines 23–46).
3. Otherwise → backward-compatible `run_baseline(...)` single-run mode (lines 48–72).

**`main()` argument parser** additions:
- `--variants` (`nargs="+"`, default `None`, lines 94–101)
- `--num-runs` (`type=int`, default `3`, lines 103–108)
- `--seed` (`type=int`, default `None`, lines 110–115)
- `--no-compare` (`action="store_true"`, default `False`, lines 117–122)
- `--list-variants` (`action="store_true"`, default `False`, lines 124–129)

**Validation** added after `parse_args()`:
- Invalid `--variants` values rejected with `parser.error()` listing valid variants (lines 133–140).
- `--task`/`--instance` required unless `--list-variants` is given (lines 142–143).

**Changed argument characteristics:** `--task` and `--instance` moved from `required=True` (argparse-level) to `default=None` with manual enforcement (lines 142–143), enabling `--list-variants` to run standalone. `--experiment` is unchanged (`default="baseline"`, `choices=["baseline"]`).

---

## 2. Review against criteria

| Criterion | Finding |
|---|---|
| **1. Backward compatibility** | ✅ `run_baseline` is still imported (line 12) and still called when `--variants` is not provided (lines 49–52), with the same kwargs (`task=args.task`, `instance_id=args.instance`). The `--experiment`/`--task`/`--instance` → `run_baseline` path is preserved for any invocation that supplied `--task`/`--instance` and no `--variants` — behavior identical to the original `HEAD` version. |
| **2. New arguments** | ✅ All five new arguments are present with correct types/defaults: `--variants` (list[str]\|None), `--num-runs` (int, default 3), `--seed` (int\|None, default None), `--no-compare` (bool, default False), `--list-variants` (bool, default False). `--list-variants` works standalone: line 142 skips the task/instance check when `list_variants` is set, and `async_main` returns early at line 21, so `--task`/`--instance` are not required. |
| **3. Logic correctness** | ✅ `async_main` branches correctly: list-variants → suite mode (`variants is not None`) → baseline mode. Invalid variant names are rejected via `parser.error()` with a message enumerating valid variants (lines 133–140). |
| **4. Imports** | ✅ `VARIANT_REGISTRY` and `run_experiment_suite` are imported correctly from `agentic_baseline.experiments.orchestrator` (lines 8–11). `run_baseline` remains imported from `agentic_baseline.experiments.runner` (line 12). |
| **5. Error handling** | ✅ `--task`/`--instance` are enforced for run modes (line 142–143) with a clear error message: `"--task and --instance are required unless --list-variants is given"`. Invalid variants produce a clear `parser.error()` listing valid variants. |

---

## 3. Issues found

No high-severity issues. The change is clean, well-structured, and backward compatible.

### Low severity

**Issue 1 — `--experiment` is a no-op (pre-existing, not a regression).**
- **Location:** lines 78–82 (`--experiment` definition); value never consumed in `async_main`.
- **Detail:** `--experiment` defaults to `"baseline"` with `choices=["baseline"]`, but its value is never passed to `run_baseline` or any other function. This was already true in the original `HEAD` version, so it is not introduced by this change, but it remains dead configuration that may mislead users into thinking it selects an experiment.
- **Recommendation:** Either document that `--experiment` is reserved/unused, remove it, or wire it through to `run_baseline` if future experiment types are added.

**Issue 2 — Help text for `--variants` describes unreachable behavior.**
- **Location:** lines 98–100 (`--variants` help string).
- **Detail:** The help states variants "default to all six registry variants when omitted in suite mode." However, omitting `--variants` routes to baseline mode (`run_baseline`), not suite mode; there is no CLI path to trigger "run all six variants" because `--variants` uses `nargs="+"` (requires at least one value). The "defaults to all six" behavior exists only in `run_experiment_suite` when called programmatically with `variants=None`.
- **Recommendation:** Reword the help to clarify that `--variants` is required to enter suite mode and must name at least one variant, e.g.: `"Variant names to run (required for suite mode; at least one). Valid variants: ..."`

**Issue 3 — No validation that `--num-runs` is positive.**
- **Location:** line 106 (`--num-runs` default `3`, no range check).
- **Detail:** `type=int` accepts `0` or negative values. `--num-runs 0` would produce an empty runs list; downstream in `orchestrator.py` (`run_experiment_variant`, line 702: `config_hash = runs[0].config_hash`) an empty `runs` list would raise `IndexError`. The CLI does not guard against this.
- **Recommendation:** Add a check such as `if args.num_runs < 1: parser.error("--num-runs must be >= 1")` after `parse_args()`.

**Issue 4 (very low / edge case) — Validation ordering with `--list-variants`.**
- **Location:** lines 133–140 run before lines 142–143.
- **Detail:** `--list-variants --variants <invalid>` hits the invalid-variant `parser.error()` at line 137 before the list-variants short-circuit, so listing variants with an invalid variant value errors instead of listing. This is cosmetic and unlikely in practice.
- **Recommendation:** Move the `--list-variants` short-circuit (or at least skip variant validation) before line 133 if desired; not required.

---

## 4. Confirmation of backward compatibility

**Confirmed: PASS.**

The existing `--experiment`/`--task`/`--instance` → `run_baseline` path is preserved exactly:
- `run_baseline` remains imported (`src/agentic_baseline/experiments/runner`, line 12).
- When `--variants` is not provided, `async_main` calls `run_baseline(task=args.task, instance_id=args.instance)` with identical arguments to the original `HEAD` version (lines 49–52).
- `--experiment` retains `default="baseline"` / `choices=["baseline"]` (line 78–82), unchanged from the original (where it was already unused).
- For any invocation that previously worked (i.e. `--task` and `--instance` supplied, no `--variants`), the modified CLI produces the same `run_baseline` call and logging output.
- The only behavioral change is *softer* enforcement: `--task`/`--instance` are no longer argparse `required=True`; they are validated manually at line 142. The end result is identical for baseline runs — missing `--task`/`--instance` still errors with a clear message.

---

## 5. Recommendations

1. Address Issue 2 (help-text mismatch) — clarify that `--variants` is required to enter suite mode, or switch `nargs="+"` to `nargs="*"` so omitting values means "all six" and truly matches the help text. If switching to `nargs="*"`, update the suite-mode detection accordingly.
2. Address Issue 3 — guard `--num-runs >= 1` at the CLI boundary to prevent the downstream `IndexError`.
3. Decide on Issue 1 — remove or document the unused `--experiment` flag to avoid confusion.
4. (Optional) Reorder validation so `--list-variants` fully short-circuits before variant-name validation (Issue 4).

---

## 6. Overall verdict

**PASS**

The CLI changes satisfy all five review criteria:
- Backward compatibility is preserved (`run_baseline` import and call path intact).
- New arguments (`--variants`, `--num-runs`, `--seed`, `--no-compare`, `--list-variants`) have correct types/defaults, and `--list-variants` works standalone without `--task`/`--instance`.
- `async_main` branches correctly among list-variants / suite / baseline modes, and invalid variant names are rejected with `parser.error()` listing valid variants.
- `VARIANT_REGISTRY` and `run_experiment_suite` are imported correctly.
- `--task`/`--instance` are enforced for run modes with a clear error message.

Only low-severity, non-blocking issues were identified (help-text inconsistency, missing `--num-runs` range guard, unused `--experiment` flag), none of which affect correctness or backward compatibility.