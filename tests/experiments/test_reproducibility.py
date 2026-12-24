"""Unit tests for the experiments reproducibility module.

Pure logic tests — no API keys, no document setup, no LLM calls.
"""

import json
from pathlib import Path

import pytest

from agentic_baseline.experiments.reproducibility import (
    capture_environment_fingerprint,
    compute_config_hash,
    derive_seed,
    verify_reproducibility,
    write_reproducibility_artifacts,
)
from agentic_baseline.experiments.schemas import EnvironmentFingerprint


# --- derive_seed ---


def test_derive_seed_is_deterministic():
    assert derive_seed(42, 0) == derive_seed(42, 0)
    assert derive_seed(12345, 7) == derive_seed(12345, 7)


def test_derive_seed_differs_by_run_index():
    seeds = [derive_seed(42, i) for i in range(10)]
    assert len(set(seeds)) == 10


def test_derive_seed_differs_by_base_seed():
    assert derive_seed(1, 0) != derive_seed(2, 0)


def test_derive_seed_within_uint32():
    for base_seed in (0, 1, 42, 2**63 - 1):
        for run_index in (0, 1, 100):
            seed = derive_seed(base_seed, run_index)
            assert 0 <= seed < 2**32


# --- compute_config_hash ---


def _hash_config(**overrides):
    data = dict(
        agent_configs=["general_purpose"],
        prompts={"system.txt": "You are a helpful assistant."},
        experiment_config={"decomposition": "none", "delegation": "disabled"},
    )
    data.update(overrides)
    return compute_config_hash(**data)


def test_compute_config_hash_is_64_hex_characters():
    config_hash = _hash_config()
    assert len(config_hash) == 64
    int(config_hash, 16)  # raises ValueError if not hexadecimal


def test_compute_config_hash_is_deterministic():
    assert _hash_config() == _hash_config()


def test_compute_config_hash_changes_with_agent_configs():
    assert _hash_config(agent_configs=["general_purpose"]) != _hash_config(
        agent_configs=["researcher"]
    )


def test_compute_config_hash_changes_with_prompts():
    assert _hash_config(prompts={"system.txt": "A"}) != _hash_config(
        prompts={"system.txt": "B"}
    )


def test_compute_config_hash_changes_with_experiment_config():
    assert _hash_config(experiment_config={"decomposition": "none"}) != _hash_config(
        experiment_config={"decomposition": "high"}
    )


def test_compute_config_hash_dict_key_order_irrelevant():
    assert compute_config_hash(
        ["a"], {"z": "1", "a": "2"}, {"b": 2, "a": 1}
    ) == compute_config_hash(["a"], {"a": "2", "z": "1"}, {"a": 1, "b": 2})


def test_compute_config_hash_with_components():
    config_hash, components = compute_config_hash(
        ["general_purpose"],
        {"system.txt": "You are a helpful assistant."},
        {"decomposition": "none"},
        include_components=True,
    )
    assert len(config_hash) == 64
    assert set(components) == {
        "agent_config_hash",
        "prompts_hash",
        "experiment_config_hash",
    }
    for component in components.values():
        assert len(component) == 64
        int(component, 16)


# --- capture_environment_fingerprint ---


def test_capture_environment_fingerprint_returns_expected_fields():
    fingerprint = capture_environment_fingerprint()
    assert isinstance(fingerprint, EnvironmentFingerprint)
    assert isinstance(fingerprint.python_version, str) and fingerprint.python_version
    assert isinstance(fingerprint.platform, str) and fingerprint.platform
    assert isinstance(fingerprint.package_versions, dict)
    assert all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in fingerprint.package_versions.items()
    )
    assert isinstance(fingerprint.numpy_present, bool)


# --- write_reproducibility_artifacts ---


def test_write_reproducibility_artifacts_writes_both_json_files(tmp_path):
    fingerprint = EnvironmentFingerprint(
        python_version="3.13.14",
        platform="Linux",
        package_versions={"pydantic": "2.9.0"},
        numpy_present=False,
    )
    write_reproducibility_artifacts(
        output_dir=tmp_path,
        seed=123,
        base_seed=42,
        run_index=2,
        config_hash="b" * 64,
        environment=fingerprint,
        temperature=0.0,
    )

    reproducibility_path = tmp_path / "reproducibility.json"
    environment_path = tmp_path / "environment.json"
    assert reproducibility_path.is_file()
    assert environment_path.is_file()

    reproducibility = json.loads(reproducibility_path.read_text(encoding="utf-8"))
    assert reproducibility["seed"] == 123
    assert reproducibility["base_seed"] == 42
    assert reproducibility["run_index"] == 2
    assert reproducibility["config_hash"] == "b" * 64
    assert reproducibility["temperature"] == 0.0
    assert reproducibility["derived_seed"] == derive_seed(42, 2)
    assert "created_at" in reproducibility

    environment_data = json.loads(environment_path.read_text(encoding="utf-8"))
    assert environment_data["python_version"] == "3.13.14"
    assert environment_data["numpy_present"] is False
    assert environment_data["package_versions"] == {"pydantic": "2.9.0"}


# --- verify_reproducibility ---


def _base_run(**overrides):
    run = dict(
        config_hash="a" * 64,
        seed=derive_seed(42, 0),
        environment=EnvironmentFingerprint(
            python_version="3.13.14",
            platform="Linux",
            package_versions={},
            numpy_present=False,
        ),
        result={"answer": "Paris"},
        metrics={"model_calls": 3, "total_cost_usd": 0.001, "total_duration_ms": 100.0},
    )
    run.update(overrides)
    return run


def test_verify_reproducibility_passes_on_identical_runs():
    run = _base_run()
    report = verify_reproducibility(run, dict(run))
    assert report["passed"] is True
    assert report["summary"]["config_hash_match"] is True
    assert report["summary"]["seed_match"] is True
    assert report["summary"]["environment_match"] is True
    assert report["summary"]["answer_equal"] is True
    assert report["summary"]["metrics_within_tolerance"] is True


def test_verify_reproducibility_fails_on_config_hash_mismatch():
    report = verify_reproducibility(_base_run(), _base_run(config_hash="b" * 64))
    assert report["passed"] is False
    assert report["checks"]["config_hash"]["passed"] is False


def test_verify_reproducibility_fails_on_seed_mismatch():
    report = verify_reproducibility(
        _base_run(), _base_run(seed=derive_seed(42, 1))
    )
    assert report["passed"] is False
    assert report["checks"]["seed"]["passed"] is False


def test_verify_reproducibility_fails_on_answer_mismatch():
    report = verify_reproducibility(
        _base_run(result={"answer": "Paris"}),
        _base_run(result={"answer": "London"}),
    )
    assert report["passed"] is False
    assert report["checks"]["answer"]["passed"] is False


def test_verify_reproducibility_fails_on_exact_metric_mismatch():
    report = verify_reproducibility(
        _base_run(metrics={"model_calls": 3}),
        _base_run(metrics={"model_calls": 5}),
    )
    assert report["passed"] is False
    assert "model_calls" in report["summary"]["metric_mismatches"]


def test_verify_reproducibility_missing_metric_is_mismatch():
    report = verify_reproducibility(
        _base_run(metrics={"model_calls": 3}),
        _base_run(metrics={}),
    )
    assert report["passed"] is False


def test_verify_reproducibility_cost_within_tolerance_passes():
    report = verify_reproducibility(
        _base_run(metrics={"total_cost_usd": 1.0}),
        _base_run(metrics={"total_cost_usd": 1.0 + 1e-5}),
    )
    assert report["passed"] is True


def test_verify_reproducibility_cost_beyond_tolerance_fails():
    report = verify_reproducibility(
        _base_run(metrics={"total_cost_usd": 1.0}),
        _base_run(metrics={"total_cost_usd": 2.0}),
    )
    assert report["passed"] is False


def test_verify_reproducibility_environment_mismatch_fails():
    report = verify_reproducibility(
        _base_run(),
        _base_run(
            environment=EnvironmentFingerprint(
                python_version="3.11",
                platform="Darwin",
                package_versions={},
                numpy_present=False,
            )
        ),
    )
    assert report["passed"] is False
    assert report["checks"]["environment"]["passed"] is False
