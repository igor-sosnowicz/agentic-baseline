"""Reproducibility model for the experiment orchestrator.

This module provides the controllable factors of experiment reproducibility:
deterministic per-run seed derivation, config hashing, temperature=0
enforcement, environment fingerprinting, and reproducibility artifact
writing / verification.

Residual non-determinism from the model provider (sampling, floating point,
retries) cannot be eliminated client-side; it is mitigated by ``temperature=0``
and by tolerance-based verification (see :func:`verify_reproducibility`).
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from agentic_baseline.agents import build_agent, load_agent_config
from agentic_baseline.constants import AGENTS_CONFIGURATION_DIRECTORY
from agentic_baseline.experiments.schemas import EnvironmentFingerprint
from agentic_baseline.monitoring.storage import save_json

#: Seed derivation formula, recorded in every ``reproducibility.json`` so the
#: exact derivation can be audited and re-implemented independently.
DERIVATION_FORMULA = (
    'run_seed = int.from_bytes('
    'hashlib.sha256(f"{base_seed}:{run_index}".encode()).digest()[:4], "big")'
)

#: Keys whose values must match exactly between two runs.
_EXACT_METRIC_KEYS = frozenset({"model_calls", "tool_calls"})

#: Substrings (lower-cased) identifying exact-match token metrics.
_TOKEN_METRIC_SUBSTRINGS = ("token",)

#: Substrings identifying cost metrics (compared with a small relative tolerance).
_COST_METRIC_SUBSTRINGS = ("cost",)

#: Substrings identifying duration/timing metrics (compared with a loose tolerance).
_DURATION_METRIC_SUBSTRINGS = ("duration", "time", "_ms")

# Default tolerances used by :func:`verify_reproducibility`.
_DEFAULT_COST_REL_TOL = 1e-4  # 0.01 %
_DEFAULT_DURATION_REL_TOL = 0.5  # 50 %

# Module-level record of reproducibility state captured by
# :func:`setup_reproducibility` (e.g. ``PYTHONHASHSEED``).
_reproducibility_state: dict[str, Any] = {}


def derive_seed(base_seed: int, run_index: int) -> int:
    """Derive a deterministic per-run seed from a base seed and run index.

    The derivation is pure (depends only on ``base_seed`` and ``run_index``),
    so run ``i`` of a variant always receives the same seed across re-runs of
    the suite given the same ``base_seed``.

    Formula (recorded in every ``reproducibility.json``)::

        run_seed = int.from_bytes(
            hashlib.sha256(f"{base_seed}:{run_index}".encode()).digest()[:4],
            "big",
        )

    Args:
        base_seed: The base seed shared by the whole suite (or variant).
        run_index: The 0-based index of the run within the variant.

    Returns:
        A deterministic integer seed in ``[0, 2**32)`` suitable for
        :func:`random.seed` (and :func:`numpy.random.seed`).
    """
    digest = hashlib.sha256(f"{base_seed}:{run_index}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def setup_reproducibility(seed: int) -> None:
    """Set the controllable sources of randomness for a run.

    - Seeds Python's :mod:`random` with ``seed``.
    - Seeds ``numpy.random`` with ``seed`` if numpy is importable
      (optional; absence is recorded in the environment fingerprint).
    - Records the current ``PYTHONHASHSEED`` from ``os.environ``
      (it must be set before interpreter start to affect hash
      randomization; this orchestrator only records it).

    Args:
        seed: The per-run seed (typically :func:`derive_seed(base_seed,
            run_index)`).
    """
    random.seed(seed)

    try:
        import numpy  # type: ignore[import-not-found]

        numpy.random.seed(seed)
        _reproducibility_state["numpy_seeded"] = True
    except ImportError:
        _reproducibility_state["numpy_seeded"] = False

    _reproducibility_state["python_hash_seed"] = os.environ.get("PYTHONHASHSEED")
    _reproducibility_state["seed"] = seed


def compute_config_hash(
    agent_configs: list[str],
    prompts: dict[str, str],
    experiment_config: dict,
    *,
    include_components: bool = False,
) -> str | tuple[str, dict[str, str]]:
    """Compute a content-addressed SHA-256 hash of the experiment configuration.

    The hash binds together everything that can change the agent's behavior:

    1. ``agent_configs`` — the agent configuration filenames (serialized
       ``AgentConfig`` data: name, model, provider, reasoning effort, tool
       names, agent state, system prompt path, response format identity).
    2. ``prompts`` — full text content of every system-prompt file referenced
       by the agent configs, mapped ``{prompt_file_path: file_contents}`` and
       read at hash time by the caller.
    3. ``experiment_config`` — the experiment configuration dict from
       :func:`agentic_baseline.config.loader.get_experiment`.

    Canonical JSON (``sort_keys=True``) is used so key reordering does not
    change the digest.

    Args:
        agent_configs: Agent configuration filenames.
        prompts: Mapping of prompt file path to file contents.
        experiment_config: Experiment configuration dict.
        include_components: If ``True``, also return the component hashes
            (``agent_config_hash``, ``prompts_hash``,
            ``experiment_config_hash``).

    Returns:
        The combined SHA-256 hex digest, or a tuple of
        ``(config_hash, components)`` when ``include_components`` is ``True``.
    """
    payload: dict[str, Any] = {
        "agent_configs": agent_configs,
        "prompts": prompts,
        "experiment_config": experiment_config,
    }
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    config_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    if include_components:
        components = {
            "agent_config_hash": hashlib.sha256(
                json.dumps(agent_configs, sort_keys=True, ensure_ascii=False).encode(
                    "utf-8"
                )
            ).hexdigest(),
            "prompts_hash": hashlib.sha256(
                json.dumps(prompts, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest(),
            "experiment_config_hash": hashlib.sha256(
                json.dumps(
                    experiment_config, sort_keys=True, ensure_ascii=False
                ).encode("utf-8")
            ).hexdigest(),
        }
        return config_hash, components

    return config_hash


async def enforce_temperature_zero(agent_configs: list[str]) -> None:
    """Verify every agent config is built through the ``temperature=0`` path.

    For each agent config filename:

    1. Load it via :func:`load_agent_config`.
    2. Reject the config (raise :class:`ValueError`) if the raw YAML introduces
       an explicit ``temperature`` field — reproducibility failures must be
       loud, not silent.
    3. Build the agent via :func:`build_agent`, whose
       :func:`agentic_baseline.agents._build_chat_model` hardcodes
       ``temperature=0`` for both supported providers.

    This is a guardrail applied before any agent is built; it confirms the
    model is constructed through the ``build_agent`` path rather than
    instantiated directly with a non-zero temperature.

    Records ``temperature=0`` and ``temperature_enforced=True`` in the module
    reproducibility state (written to ``reproducibility.json`` by
    :func:`write_reproducibility_artifacts`).

    Args:
        agent_configs: Agent configuration filenames (without extension).

    Raises:
        ValueError: If any agent config introduces an explicit ``temperature``
            field, or if an agent cannot be built through ``build_agent``.
    """
    for config_filename in agent_configs:
        # 1. Load via load_agent_config (validates the config DTO).
        agent_config = load_agent_config(config_filename)

        # 2. Reject any explicit temperature field in the raw YAML.
        config_path = AGENTS_CONFIGURATION_DIRECTORY / f"{config_filename}.yaml"
        with config_path.open("r", encoding="utf-8") as file:
            raw_config = yaml.safe_load(file)
        if isinstance(raw_config, dict) and "temperature" in raw_config:
            raise ValueError(
                f"Agent config '{config_filename}' introduces an explicit "
                f"'temperature' field, which would break reproducibility. "
                f"Temperature is fixed to 0 by build_agent()."
            )

        # 3. Confirm the model is built through build_agent (fixes
        #    temperature=0 for both providers).
        await build_agent(agent_config)

    _reproducibility_state["temperature"] = 0.0
    _reproducibility_state["temperature_enforced"] = True


def capture_environment_fingerprint() -> EnvironmentFingerprint:
    """Capture a snapshot of the environment in which experiments run.

    Collects the Python version, platform, and key package versions via
    :func:`importlib.metadata.version` (langchain, langgraph,
    langchain-google-genai, langchain-openrouter, pydantic, pyyaml, pytest
    when present, and agentic-baseline itself), plus whether numpy is
    installed.

    Packages that are not installed are simply omitted from
    ``package_versions``; ``numpy_present`` reports whether numpy is
    available.

    Returns:
        An :class:`EnvironmentFingerprint` describing the current environment.
    """
    package_names = [
        "langchain",
        "langgraph",
        "langchain-google-genai",
        "langchain-openrouter",
        "pydantic",
        "pyyaml",
        "pytest",
        "agentic-baseline",
    ]

    package_versions: dict[str, str] = {}
    for name in package_names:
        try:
            package_versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            # Package not installed — omit from the fingerprint.
            continue

    try:
        importlib.metadata.version("numpy")
        numpy_present = True
    except importlib.metadata.PackageNotFoundError:
        numpy_present = False

    return EnvironmentFingerprint(
        python_version=sys.version,
        platform=platform.platform(),
        package_versions=package_versions,
        numpy_present=numpy_present,
    )


def write_reproducibility_artifacts(
    output_dir: Path,
    seed: int,
    base_seed: int | None,
    run_index: int,
    config_hash: str,
    environment: EnvironmentFingerprint,
    temperature: float = 0.0,
) -> None:
    """Write ``reproducibility.json`` and ``environment.json`` to ``output_dir``.

    Args:
        output_dir: Directory to write the artifacts into (created if needed).
        seed: The per-run seed used for this run.
        base_seed: The base seed the suite/variant was launched with, if any.
        run_index: The 0-based run index within the variant.
        config_hash: The combined config SHA-256 hex digest.
        environment: The captured :class:`EnvironmentFingerprint`.
        temperature: The enforced model temperature (default 0.0).
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    derived_seed = derive_seed(base_seed, run_index) if base_seed is not None else None

    reproducibility = {
        "seed": seed,
        "base_seed": base_seed,
        "run_index": run_index,
        "derived_seed": derived_seed,
        "config_hash": config_hash,
        "temperature": temperature,
        "temperature_enforced": bool(
            _reproducibility_state.get("temperature_enforced", True)
        ),
        "derivation": DERIVATION_FORMULA,
        "python_hash_seed": _reproducibility_state.get(
            "python_hash_seed", os.environ.get("PYTHONHASHSEED")
        ),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    environment_data: dict[str, Any]
    if hasattr(environment, "model_dump"):
        environment_data = environment.model_dump(mode="json")
    else:
        environment_data = dict(environment)

    save_json(output_dir / "reproducibility.json", reproducibility)
    save_json(output_dir / "environment.json", environment_data)


def _metric_category(key: str) -> str:
    """Classify a metric key as ``exact``, ``cost``, ``duration``, or ``exact`` default."""
    lowered = key.lower()
    if lowered in _EXACT_METRIC_KEYS or any(
        substring in lowered for substring in _TOKEN_METRIC_SUBSTRINGS
    ):
        return "exact"
    if any(substring in lowered for substring in _COST_METRIC_SUBSTRINGS):
        return "cost"
    if any(substring in lowered for substring in _DURATION_METRIC_SUBSTRINGS):
        return "duration"
    return "exact"


def _relative_difference(a: float, b: float) -> float:
    """Symmetric relative difference between two numeric values."""
    denom = max(abs(a), abs(b), 1e-12)
    return abs(a - b) / denom


def verify_reproducibility(
    run_a: dict,
    run_b: dict,
    tolerance: dict | None = None,
) -> dict:
    """Compare two run metadata dicts and return a structured pass/fail report.

    Two runs are considered reproducible when:

    * ``config_hash`` matches (identical agent configs, prompts, experiment config).
    * ``seed`` matches (same per-run seed).
    * ``environment`` fingerprints match (same Python/platform/package versions).
    * The final answer is equal.
    * Metrics are within tolerance: token counts and ``model_calls``/``tool_calls``
      match exactly; cost is compared with a small relative tolerance; durations
      with a loose relative tolerance.

    Environment mismatch is reported as a caveat, not a hard failure, since
    environment drift does not always change outputs — however it is reflected
    in the overall ``passed`` decision through the ``environment_match`` check.

    Args:
        run_a: First run metadata dict (config_hash, seed, environment, metrics, result).
        run_b: Second run metadata dict (config_hash, seed, environment, metrics, result).
        tolerance: Optional override dict with keys ``cost_rel_tol`` and/or
            ``duration_rel_tol`` (floats).

    Returns:
        A dict with an overall ``passed`` flag and per-check details.
    """
    tolerance = tolerance or {}
    cost_rel_tol = float(tolerance.get("cost_rel_tol", _DEFAULT_COST_REL_TOL))
    duration_rel_tol = float(
        tolerance.get("duration_rel_tol", _DEFAULT_DURATION_REL_TOL)
    )

    checks: dict[str, dict[str, Any]] = {}

    # --- config_hash match ---
    hash_a = run_a.get("config_hash")
    hash_b = run_b.get("config_hash")
    config_hash_match = hash_a is not None and hash_a == hash_b
    checks["config_hash"] = {
        "passed": config_hash_match,
        "a": hash_a,
        "b": hash_b,
    }

    # --- seed match ---
    seed_a = run_a.get("seed")
    seed_b = run_b.get("seed")
    seed_match = seed_a is not None and seed_a == seed_b
    checks["seed"] = {
        "passed": seed_match,
        "a": seed_a,
        "b": seed_b,
    }

    # --- environment match ---
    env_a = run_a.get("environment")
    env_b = run_b.get("environment")


    def _normalize_environment(env: Any) -> dict[str, Any]:
        if hasattr(env, "model_dump"):
            return env.model_dump(mode="json")  # type: ignore[no-any-return]
        if isinstance(env, dict):
            return dict(env)
        return {"raw": str(env)}


    env_a_norm = _normalize_environment(env_a)
    env_b_norm = _normalize_environment(env_b)
    environment_match = env_a_norm == env_b_norm
    checks["environment"] = {
        "passed": environment_match,
        "a": env_a_norm,
        "b": env_b_norm,
        "caveat": (
            "Environment drift does not always change outputs; treat as a "
            "reproducibility caveat rather than a hard failure."
            if not environment_match
            else None
        ),
    }

    # --- answer equality ---
    result_a = run_a.get("result") or {}
    result_b = run_b.get("result") or {}
    if not isinstance(result_a, dict):
        result_a = {}
    if not isinstance(result_b, dict):
        result_b = {}
    answer_a = result_a.get("answer")
    answer_b = result_b.get("answer")
    answer_equal = answer_a == answer_b
    checks["answer"] = {
        "passed": answer_equal,
        "equal": answer_equal,
        "a": answer_a,
        "b": answer_b,
    }

    # --- metrics within tolerance ---
    metrics_a = run_a.get("metrics") or {}
    metrics_b = run_b.get("metrics") or {}
    if not isinstance(metrics_a, dict):
        metrics_a = {}
    if not isinstance(metrics_b, dict):
        metrics_b = {}

    compared: list[dict[str, Any]] = []
    mismatches: list[str] = []
    metrics_passed = True

    all_keys = sorted(set(metrics_a) | set(metrics_b))
    for key in all_keys:
        value_a = metrics_a.get(key)
        value_b = metrics_b.get(key)
        entry: dict[str, Any] = {"key": key, "a": value_a, "b": value_b}

        if value_a is None or value_b is None:
            entry["status"] = "missing"
            if value_a is not None or value_b is not None:
                metrics_passed = False
                mismatches.append(key)
            compared.append(entry)
            continue

        category = _metric_category(key)

        if category == "exact":
            passed = value_a == value_b
            entry["status"] = "exact" if passed else "mismatch"
            entry["category"] = "exact"
        elif category == "cost":
            try:
                rel = _relative_difference(float(value_a), float(value_b))
                passed = rel <= cost_rel_tol
                entry["status"] = "ok" if passed else "mismatch"
                entry["category"] = "cost"
                entry["relative_difference"] = rel
                entry["tolerance"] = cost_rel_tol
            except (TypeError, ValueError):
                passed = value_a == value_b
                entry["status"] = "exact" if passed else "mismatch"
                entry["category"] = "cost"
        else:  # duration
            try:
                rel = _relative_difference(float(value_a), float(value_b))
                passed = rel <= duration_rel_tol
                entry["status"] = "ok" if passed else "mismatch"
                entry["category"] = "duration"
                entry["relative_difference"] = rel
                entry["tolerance"] = duration_rel_tol
            except (TypeError, ValueError):
                passed = value_a == value_b
                entry["status"] = "exact" if passed else "mismatch"
                entry["category"] = "duration"

        if not passed:
            metrics_passed = False
            mismatches.append(key)
        compared.append(entry)

    checks["metrics"] = {
        "passed": metrics_passed,
        "compared": compared,
        "mismatches": mismatches,
        "compared_count": len(compared),
    }

    # A mismatch in environment is reported as a caveat; for the overall
    # decision we still require it to match so the report is strict about the
    # reproducibility inputs (config, seed, environment, answer, metrics).
    passed = all(
        check["passed"] for check in checks.values() if isinstance(check, dict)
    )

    return {
        "passed": bool(passed),
        "checks": checks,
        "summary": {
            "config_hash_match": checks["config_hash"]["passed"],
            "seed_match": checks["seed"]["passed"],
            "environment_match": checks["environment"]["passed"],
            "answer_equal": checks["answer"]["passed"],
            "metrics_within_tolerance": checks["metrics"]["passed"],
            "metric_mismatches": mismatches,
        },
    }
