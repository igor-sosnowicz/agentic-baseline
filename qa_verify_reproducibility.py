#!/usr/bin/env python3
"""Standalone QA validation for the Contradictor benchmark experiment.

Checks (no API keys, no LLM calls; pure logic + file-system checks):

1. Reproducibility verification
    * derive_seed determinism / range / formula
    * compute_config_hash determinism (64-hex) + sensitivity
    * verify_reproducibility passes on identical synthetic run records
    * verify_reproducibility fails on config_hash / seed / answer /
      model_calls mismatches
    * environment fingerprint fields + cross-run equality
    * write_reproducibility_artifacts writes reproducibility.json and
      environment.json with all required fields
2. Budget reconciliation ($4 max across ALL runs incl. prototyping/tests)
    * 6 variants x 3 runs = 18 runs total
    * gemini-2.5-flash free tier (MODEL_PRICING input/output == None)
    * conservative per-run estimate: 50K input + 5K output tokens
    * estimated total cost vs $4.00 budget
    * total_cost_usd in metrics would be None (free model) / $0
3. Codebase integrity
    * 6 registry variants match the design spec
    * every referenced agent-config YAML exists under agent-configs/
    * every prompt referenced by a config exists under prompts/
    * data/documents/ has at least 2 documents

Run: PYTHONPATH=src python qa_verify_reproducibility.py   (use the project .venv)
Exit code: 0 if all checks pass, non-zero otherwise.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
from pathlib import Path

# Allow running both with and without PYTHONPATH=src.
REPO_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from agentic_baseline.constants import (
    AGENTS_CONFIGURATION_DIRECTORY,
    DOCUMENTS_DIRECTORY,
    PROJECT_ROOT,
)
from agentic_baseline.config.loader import get_experiment
from agentic_baseline.config.schemas import DecompositionLevel
from agentic_baseline.experiments.orchestrator import VARIANT_REGISTRY
from agentic_baseline.experiments.reproducibility import (
    DERIVATION_FORMULA,
    capture_environment_fingerprint,
    compute_config_hash,
    derive_seed,
    verify_reproducibility,
    write_reproducibility_artifacts,
)
from agentic_baseline.monitoring.pricing import MODEL_PRICING, calculate_cost

# ---------------------------------------------------------------------------
# Configuration for the QA checks
# ---------------------------------------------------------------------------

BUDGET_USD = 4.00
VARIANTS_PER_SUITE = 6
RUNS_PER_VARIANT = 3
TOTAL_RUNS = VARIANTS_PER_SUITE * RUNS_PER_VARIANT  # 18
ESTIMATED_INPUT_TOKENS_PER_RUN = 50_000  # conservative upper bound
ESTIMATED_OUTPUT_TOKENS_PER_RUN = 5_000  # conservative upper bound
MODEL_NAME = "gemini-2.5-flash"

# Design spec for the six Contradictor benchmark variants.
# (task_framing, decomposition level name, agent configs, experiment name)
EXPECTED_VARIANTS: dict[str, tuple[str, str, list[str], str]] = {
    "general-baseline": ("general", "NONE", ["general-purpose"], "baseline"),
    "specific-baseline": ("task", "NONE", ["task-specific"], "baseline"),
    "general-high-level": (
        "general",
        "HIGH",
        ["general-purpose-argument-finder", "general-purpose-argument-analyst",
         "general-purpose-finaliser"],
        "high_level",
    ),
    "specific-high-level": (
        "task",
        "HIGH",
        ["task-specific-argument-finder", "task-specific-argument-analyst",
         "task-specific-finaliser"],
        "high_level",
    ),
    "general-low-level": (
        "general",
        "LOW",
        ["general-purpose-argument-finder", "general-purpose-argument-analyst",
         "general-purpose-finaliser"],
        "low_level",
    ),
    "specific-low-level": (
        "task",
        "LOW",
        ["task-specific-argument-finder", "task-specific-argument-analyst",
         "task-specific-finaliser"],
        "low_level",
    ),
}

REPRODUCIBILITY_JSON_REQUIRED_FIELDS = {
    "seed",
    "base_seed",
    "run_index",
    "config_hash",
    "temperature",
    "temperature_enforced",
    "derivation",
    "python_hash_seed",
    "created_at",
}

ENVIRONMENT_JSON_REQUIRED_FIELDS = {
    "python_version",
    "platform",
    "package_versions",
    "numpy_present",
}


class QARunner:
    """Accumulates check results and prints a grouped PASS/FAIL report."""

    def __init__(self) -> None:
        self.results: list[tuple[str, str, bool, str]] = []

    def check(self, group: str, name: str, passed: bool, detail: str = "") -> None:
        self.results.append((group, name, bool(passed), detail))

    def _print(self) -> None:
        width = 72
        print("=" * width)
        print("QA VALIDATION — Contradictor benchmark: reproducibility + $4 budget")
        print("=" * width)

        groups: dict[str, list[tuple[str, bool, str]]] = {}
        for group, name, passed, detail in self.results:
            groups.setdefault(group, []).append((name, passed, detail))

        all_passed = True
        for group, checks in groups.items():
            group_passed = all(p for _, p, _ in checks)
            all_passed = all_passed and group_passed
            status = "PASS" if group_passed else "FAIL"
            print(f"\n[{group}] {status} ({sum(p for _, p, _ in checks)}/{len(checks)})")
            for name, passed, detail in checks:
                mark = "PASS" if passed else "FAIL"
                print(f"  [{mark}] {name}" + (f" — {detail}" if detail else ""))

        print("\n" + "=" * width)
        print(f"OVERALL: {'ALL CHECKS PASSED' if all_passed else 'SOME CHECKS FAILED'}")
        print("=" * width)

    def exit_code(self) -> int:
        return 0 if all(passed for _, _, passed, _ in self.results) else 1


qa = QARunner()


# ===========================================================================
# 1. Reproducibility verification
# ===========================================================================

def group_reproducibility_seed() -> None:
    g = "reproducibility.seed"
    base_seed, run_index = 42, 0

    # Determinism: same inputs -> same output across repeated calls.
    repeated = [derive_seed(base_seed, run_index) for _ in range(10)]
    qa.check(
        g,
        "derive_seed deterministic (same base_seed/run_index -> same output)",
        all(v == repeated[0] for v in repeated),
        f"seed={repeated[0]}",
    )

    # Range: seed must be a 32-bit unsigned integer.
    qa.check(
        g,
        "derive_seed output in [0, 2^32)",
        all(0 <= v < 2**32 for v in repeated),
    )

    # Different run indexes derive different seeds.
    qa.check(
        g,
        "derive_seed varies with run_index",
        derive_seed(base_seed, 0) != derive_seed(base_seed, 1),
    )

    # Recorded derivation formula matches the implementation.
    expected = int.from_bytes(
        hashlib.sha256(f"{base_seed}:{run_index}".encode("utf-8")).digest()[:4],
        "big",
    )
    qa.check(
        g,
        "derive_seed matches recorded DERIVATION_FORMULA",
        derive_seed(base_seed, run_index) == expected,
        DERIVATION_FORMULA,
    )


def group_reproducibility_config_hash() -> None:
    g = "reproducibility.config_hash"
    prompts_path = PROJECT_ROOT / "prompts" / "general-purpose.md"
    prompts = {str(prompts_path): prompts_path.read_text(encoding="utf-8")}
    experiment_config = get_experiment("baseline").model_dump(mode="json")

    h_a = compute_config_hash(["general-purpose"], prompts, experiment_config)
    h_b = compute_config_hash(["general-purpose"], dict(prompts), experiment_config)

    # Determinism: same inputs -> same digest.
    qa.check(
        g,
        "compute_config_hash deterministic (same inputs -> same digest)",
        h_a == h_b,
    )
    # Digest shape: 64 lowercase hex characters.
    qa.check(
        g,
        "compute_config_hash is a 64-hex SHA-256 digest",
        len(h_a) == 64 and all(c in "0123456789abcdef" for c in h_a),
        h_a,
    )

    # Sensitivity: changing prompt text changes the digest.
    prompts_changed = {
        str(prompts_path): prompts[str(prompts_path)] + "\n# sensitivity probe\n"
    }
    h_changed_prompt = compute_config_hash(
        ["general-purpose"], prompts_changed, experiment_config
    )
    qa.check(
        g,
        "compute_config_hash sensitive to prompt changes",
        h_a != h_changed_prompt,
    )

    # Sensitivity: changing the experiment config changes the digest.
    config_changed = dict(experiment_config)
    config_changed["execution"] = "sequential"
    h_changed_config = compute_config_hash(
        ["general-purpose"], prompts, config_changed
    )
    qa.check(
        g,
        "compute_config_hash sensitive to experiment config changes",
        h_a != h_changed_config,
    )

    # Sensitivity: changing the agent config list changes the digest.
    h_changed_agent = compute_config_hash(
        ["task-specific"], prompts, experiment_config
    )
    qa.check(
        g,
        "compute_config_hash sensitive to agent config changes",
        h_a != h_changed_agent,
    )


def _synthetic_run_record(
    *,
    config_hash: str,
    seed: int,
    environment,
    answer: str = "The claim is unsupported by the provided document.",
    model_calls: int = 3,
    tool_calls: int = 2,
    total_cost_usd: float = 0.0,
) -> dict:
    return {
        "config_hash": config_hash,
        "seed": seed,
        "environment": environment,
        "result": {"answer": answer},
        "metrics": {
            "model_calls": model_calls,
            "tool_calls": tool_calls,
            "input_tokens": 12_000,
            "output_tokens": 1_500,
            "total_cost_usd": total_cost_usd,
            "duration_ms": 1200.0,
        },
    }


def group_reproducibility_verify_pass() -> None:
    g = "reproducibility.verify_pass"
    environment = capture_environment_fingerprint()
    record = _synthetic_run_record(
        config_hash="a" * 64,
        seed=derive_seed(7, 3),
        environment=environment,
    )

    report = verify_reproducibility(record, dict(record))
    qa.check(
        g,
        "verify_reproducibility passes on two identical run records",
        report["passed"] is True,
    )
    boolean_flags = (
        "config_hash_match",
        "seed_match",
        "environment_match",
        "answer_equal",
        "metrics_within_tolerance",
    )
    qa.check(
        g,
        "all five boolean summary flags True for identical records",
        all(report["summary"][key] for key in boolean_flags)
        and report["summary"]["metric_mismatches"] == [],
        json.dumps(report["summary"]),
    )


def group_reproducibility_verify_fail() -> None:
    g = "reproducibility.verify_fail"
    environment = capture_environment_fingerprint()
    base = _synthetic_run_record(
        config_hash="a" * 64,
        seed=derive_seed(7, 3),
        environment=environment,
    )

    def check_failure(name: str, mutate) -> None:
        # deepcopy: base and bad must not share the nested metrics dict.
        bad = copy.deepcopy(base)
        mutate(bad)
        report = verify_reproducibility(base, bad)
        qa.check(
            g,
            f"verify_reproducibility fails on {name}",
            report["passed"] is False,
            f"passed={report['passed']}",
        )

    check_failure("config_hash mismatch", lambda r: r.__setitem__("config_hash", "b" * 64))
    check_failure("seed mismatch", lambda r: r.__setitem__("seed", 999))
    check_failure(
        "answer mismatch",
        lambda r: r.__setitem__("result", {"answer": "A different answer."}),
    )
    check_failure(
        "model_calls mismatch beyond tolerance (exact-match metric)",
        lambda r: r["metrics"].__setitem__("model_calls", 7),
    )

    # Negative control: only a duration change (loose tolerance) still passes.
    slow = dict(base)
    slow["metrics"] = dict(base["metrics"], duration_ms=base["metrics"]["duration_ms"] * 2)
    report = verify_reproducibility(base, slow)
    qa.check(
        g,
        "verify_reproducibility tolerates large duration changes",
        report["passed"] is True,
        f"duration 1200ms -> 2400ms within 50% tolerance: {report['passed']}",
    )


def group_reproducibility_environment() -> None:
    g = "reproducibility.environment"
    fp_a = capture_environment_fingerprint()
    fp_b = capture_environment_fingerprint()
    env_a = fp_a.model_dump()
    env_b = fp_b.model_dump()

    qa.check(
        g,
        "environment fingerprint contains all expected fields",
        set(env_a.keys()) >= ENVIRONMENT_JSON_REQUIRED_FIELDS,
        sorted(env_a.keys()),
    )
    qa.check(
        g,
        "environment fingerprint field types valid",
        isinstance(env_a["python_version"], str)
        and isinstance(env_a["platform"], str)
        and isinstance(env_a["package_versions"], dict)
        and isinstance(env_a["numpy_present"], bool),
    )
    qa.check(
        g,
        "environment fingerprint matches between two runs",
        env_a == env_b,
    )


def group_reproducibility_artifacts() -> None:
    g = "reproducibility.artifacts"
    environment = capture_environment_fingerprint()
    config_hash = "a" * 64
    seed, base_seed, run_index = 123, 42, 2

    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        write_reproducibility_artifacts(
            output_dir,
            seed=seed,
            base_seed=base_seed,
            run_index=run_index,
            config_hash=config_hash,
            environment=environment,
            temperature=0.0,
        )

        reproducibility_path = output_dir / "reproducibility.json"
        environment_path = output_dir / "environment.json"
        qa.check(
            g,
            "write_reproducibility_artifacts writes reproducibility.json",
            reproducibility_path.is_file(),
        )
        qa.check(
            g,
            "write_reproducibility_artifacts writes environment.json",
            environment_path.is_file(),
        )

        reproducibility = json.loads(reproducibility_path.read_text(encoding="utf-8"))
        environment_data = json.loads(environment_path.read_text(encoding="utf-8"))

        qa.check(
            g,
            "reproducibility.json has all required fields",
            set(reproducibility.keys()) >= REPRODUCIBILITY_JSON_REQUIRED_FIELDS,
            sorted(reproducibility.keys()),
        )
        qa.check(
            g,
            "environment.json has all required fields",
            set(environment_data.keys()) >= ENVIRONMENT_JSON_REQUIRED_FIELDS,
            sorted(environment_data.keys()),
        )
        qa.check(
            g,
            "reproducibility.json recorded values correct",
            reproducibility["seed"] == seed
            and reproducibility["base_seed"] == base_seed
            and reproducibility["run_index"] == run_index
            and reproducibility["config_hash"] == config_hash
            and reproducibility["temperature"] == 0.0
            and reproducibility["temperature_enforced"] is True
            and reproducibility["derivation"] == DERIVATION_FORMULA
            and reproducibility["derived_seed"] == derive_seed(base_seed, run_index),
        )


# ===========================================================================
# 2. Budget reconciliation ($4 max across ALL runs)
# ===========================================================================

def group_budget() -> None:
    g = "budget.reconciliation"
    pricing = MODEL_PRICING.get(MODEL_NAME)

    qa.check(
        g,
        f"MODEL_PRICING has entry for model '{MODEL_NAME}'",
        pricing is not None,
    )
    qa.check(
        g,
        f"'{MODEL_NAME}' free tier: input pricing is None",
        pricing is not None and pricing["input"] is None,
    )
    qa.check(
        g,
        f"'{MODEL_NAME}' free tier: output pricing is None",
        pricing is not None and pricing["output"] is None,
    )

    # Actual per-run cost via the same pricing function used by the callbacks.
    per_run_cost = calculate_cost(
        {"input_tokens": ESTIMATED_INPUT_TOKENS_PER_RUN,
         "output_tokens": ESTIMATED_OUTPUT_TOKENS_PER_RUN},
        MODEL_NAME,
    )
    qa.check(
        g,
        "calculate_cost returns None for the free model (actual per-run cost $0)",
        per_run_cost is None,
    )

    # Worst-case estimated total: 18 runs x 55K tokens x $0 = $0.
    estimated_total_usd = 0.0 if per_run_cost is None else (
        per_run_cost * TOTAL_RUNS
    )
    within_budget = estimated_total_usd < BUDGET_USD
    qa.check(
        g,
        f"estimated total cost ({TOTAL_RUNS} runs x "
        f"{ESTIMATED_INPUT_TOKENS_PER_RUN + ESTIMATED_OUTPUT_TOKENS_PER_RUN:,} "
        f"tokens x $0) = ${estimated_total_usd:.2f} << ${BUDGET_USD:.2f} budget",
        within_budget,
        f"headroom: ${BUDGET_USD - estimated_total_usd:.2f}",
    )

    # Illustrative paid-tier upper bound (NOT the actual cost): even at an
    # inflated $1.00/1M input + $4.00/1M output the suite stays under $4.
    illustrative_per_run_usd = (
        ESTIMATED_INPUT_TOKENS_PER_RUN * 1.00
        + ESTIMATED_OUTPUT_TOKENS_PER_RUN * 4.00
    ) / 1_000_000
    illustrative_total_usd = illustrative_per_run_usd * TOTAL_RUNS
    qa.check(
        g,
        "illustrative paid-tier upper bound ($1.00 in / $4.00 out per 1M tokens) "
        f"= ${illustrative_total_usd:.2f} still << ${BUDGET_USD:.2f}",
        illustrative_total_usd < BUDGET_USD,
    )


# ===========================================================================
# 3. Codebase integrity
# ===========================================================================

def group_codebase_integrity() -> None:
    g = "codebase.integrity"
    prompts_dir = PROJECT_ROOT / "prompts"
    agent_configs_dir = AGENTS_CONFIGURATION_DIRECTORY
    documents_dir = DOCUMENTS_DIRECTORY

    # All six design-spec variants present in the registry.
    registry_names = set(VARIANT_REGISTRY.keys())
    expected_names = set(EXPECTED_VARIANTS.keys())
    qa.check(
        g,
        f"VARIANT_REGISTRY has exactly the 6 design-spec variants "
        f"(sorted: {sorted(expected_names)})",
        registry_names == expected_names,
        f"registry: {sorted(registry_names)}",
    )

    # Each registered variant matches its design-spec fields.
    spec_fields_ok = True
    spec_details: list[str] = []
    for name, (framing, decomposition, agent_configs, experiment_name) in (
        EXPECTED_VARIANTS.items()
    ):
        spec = VARIANT_REGISTRY.get(name)
        if spec is None:
            spec_fields_ok = False
            spec_details.append(f"{name}: missing from registry")
            continue
        problems = []
        if spec.task_framing != framing:
            problems.append(f"task_framing={spec.task_framing!r} != {framing!r}")
        if spec.decomposition.name != decomposition:
            problems.append(
                f"decomposition={spec.decomposition.name!r} != {decomposition!r}"
            )
        if list(spec.agent_configs) != agent_configs:
            problems.append(
                f"agent_configs={list(spec.agent_configs)} != {agent_configs}"
            )
        if spec.experiment_name != experiment_name:
            problems.append(f"experiment_name={spec.experiment_name!r} != {experiment_name!r}")
        if problems:
            spec_fields_ok = False
            spec_details.append(f"{name}: {'; '.join(problems)}")
    qa.check(
        g,
        "every registry variant matches its design-spec fields",
        spec_fields_ok,
        "; ".join(spec_details) if spec_details else "all 6 variants match",
    )

    # Every agent-config YAML referenced by variants (incl. subagents) exists.
    missing_configs: list[str] = []
    configs_without_temperature: list[str] = []
    referenced_config_names: set[str] = set()
    for spec in VARIANT_REGISTRY.values():
        referenced_config_names.update(spec.agent_configs)
        for subagent_list in spec.subagents.values():
            referenced_config_names.update(subagent_list)
    for config_name in sorted(referenced_config_names):
        config_path = agent_configs_dir / f"{config_name}.yaml"
        if not config_path.is_file():
            missing_configs.append(config_name)
            continue
        # Reproducibility guardrail: no explicit `temperature` field in YAML.
        import yaml  # local import, PyYAML is a project dependency

        with config_path.open("r", encoding="utf-8") as file:
            raw = yaml.safe_load(file)
        if isinstance(raw, dict) and "temperature" in raw:
            configs_without_temperature.append(config_name)
    qa.check(
        g,
        f"all {len(referenced_config_names)} referenced agent-config YAMLs exist "
        f"under agent-configs/",
        not missing_configs,
        f"missing: {missing_configs}" if missing_configs else "none missing",
    )
    qa.check(
        g,
        "no referenced agent-config YAML introduces an explicit `temperature` field "
        "(temperature=0 is enforced by build_agent)",
        not configs_without_temperature,
        f"violating: {configs_without_temperature}" if configs_without_temperature else "none",
    )

    # Every prompt file referenced by an agent config exists under prompts/.
    missing_prompts: list[str] = []
    for config_name in sorted(referenced_config_names):
        config_path = agent_configs_dir / f"{config_name}.yaml"
        if not config_path.is_file():
            continue
        import yaml

        with config_path.open("r", encoding="utf-8") as file:
            raw = yaml.safe_load(file)
        prompt_path = Path(raw.get("system_prompt_path", ""))
        # system_prompt_path values (e.g. "./prompts/general-purpose.md") are
        # relative to the repository root / current working directory when the
        # agent reads the prompt file (see AgentConfig.get_system_prompt).
        resolved = (PROJECT_ROOT / prompt_path).resolve()
        if not resolved.is_file():
            missing_prompts.append(f"{config_name}: {raw.get('system_prompt_path')}")
    qa.check(
        g,
        "all prompts referenced by agent configs exist under prompts/",
        not missing_prompts,
        f"missing: {missing_prompts}" if missing_prompts else "none missing",
    )

    # data/documents/ has at least 2 documents (1 ref + 1 counter for N=2 mode).
    documents = sorted(documents_dir.glob("*.txt")) if documents_dir.is_dir() else []
    qa.check(
        g,
        f"data/documents/ has at least 2 documents (found {len(documents)})",
        len(documents) >= 2,
        ", ".join(p.name for p in documents),
    )


# ===========================================================================
# main
# ===========================================================================

def main() -> int:
    for group_fn in (
        group_reproducibility_seed,
        group_reproducibility_config_hash,
        group_reproducibility_verify_pass,
        group_reproducibility_verify_fail,
        group_reproducibility_environment,
        group_reproducibility_artifacts,
        group_budget,
        group_codebase_integrity,
    ):
        try:
            group_fn()
        except Exception as exc:  # record and continue, never crash the report
            group_name = group_fn.__name__.replace("group_", "")
            qa.check(group_name, f"{group_fn.__name__} raised", False, repr(exc))

    qa._print()
    return qa.exit_code()


if __name__ == "__main__":
    raise SystemExit(main())
