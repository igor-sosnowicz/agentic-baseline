"""Offline prompt-policy tests for the claim finder and benchmark validity.

No model or API calls: the prompt files under ``prompts/`` are read and checked
against the corpus search semantics in ``knowledge/local_files.py``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = REPO_ROOT / "prompts"

CLAIM_FINDER_PROMPTS = [
    "task-specific-claim-finder.md",
    "general-purpose-claim-finder.md",
]


@pytest.mark.parametrize("prompt_name", CLAIM_FINDER_PROMPTS)
def test_claim_finder_prompt_uses_token_matching_guidance(prompt_name: str) -> None:
    text = (PROMPTS_DIR / prompt_name).read_text(encoding="utf-8")
    lowered = text.lower()

    # The old (wrong) multi-word rule must be gone: every token must match.
    assert "never a single word" not in lowered
    assert "at least 2 words" not in lowered
    assert "single-word query" not in lowered

    assert "every" in lowered and "query token" in lowered
    assert "religion science argument" in lowered
    assert "at most **5**" in lowered
    assert "at most **3**" in lowered

    # Claims must still carry provenance and a style note.
    assert "document_id" in lowered
    assert "verbatim" in lowered
    assert "style" in lowered or "rhetoric" in lowered

    # Reading is explicitly allowed and budgeted.
    assert "read_document" in lowered
    assert "do not use `read_document`" not in lowered


@pytest.mark.parametrize(
    "prompt_name", ["general-purpose.md", "task-specific.md"]
)
def test_main_prompts_state_empty_report_is_a_failed_run(prompt_name: str) -> None:
    text = (PROMPTS_DIR / prompt_name).read_text(encoding="utf-8").lower()
    assert "empty report is a failed run" in text
    assert "must not be presented as success" in text


def test_benchmark_validity_policy_document_covers_key_rules() -> None:
    text = (REPO_ROOT / "docs" / "benchmark-validity-policy.md").read_text(
        encoding="utf-8"
    )
    assert "EmptyReport" in text
    assert "NodeError" in text
    assert "MissingReport" in text
    assert "zero relations" in text.lower()
    assert 'tool_choice="required"' in text
