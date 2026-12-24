"""Offline tests for the experiment CLI parser."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from agentic_baseline.main import build_parser, main


def test_cli_defaults_for_benchmark_metrics():
    args = build_parser().parse_args(["--task", "find counterarguments"])

    assert args.golden_dataset is None
    assert args.metric_match_mode == "fuzzy"


def test_cli_accepts_golden_dataset_and_match_mode():
    args = build_parser().parse_args(
        [
            "--task",
            "find counterarguments",
            "--golden-dataset",
            "/tmp/argument-annotations.json",
            "--metric-match-mode",
            "exact",
        ]
    )

    assert args.golden_dataset == Path("/tmp/argument-annotations.json")
    assert args.metric_match_mode == "exact"


@pytest.mark.parametrize("mode", ["exact", "normalized", "fuzzy"])
def test_cli_accepts_all_metric_match_modes(mode):
    args = build_parser().parse_args(
        ["--task", "task", "--metric-match-mode", mode]
    )
    assert args.metric_match_mode == mode


def test_cli_rejects_unknown_metric_match_mode():
    with pytest.raises(SystemExit):
        build_parser().parse_args(
            ["--task", "task", "--metric-match-mode", "loose"]
        )


@pytest.mark.parametrize("num_runs", ["0", "-1"])
def test_cli_rejects_non_positive_num_runs(monkeypatch, num_runs):
    monkeypatch.setattr(
        sys,
        "argv",
        ["prog", "--task", "task", "--num-runs", num_runs],
    )
    with pytest.raises(SystemExit):
        main()
