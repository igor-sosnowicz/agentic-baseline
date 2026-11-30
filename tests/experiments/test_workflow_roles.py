"""Tests for :func:`agentic_baseline.workflow.roles.role_of`."""

import pytest

from agentic_baseline.workflow.roles import CANONICAL_ROLES, role_of


@pytest.mark.parametrize("role", CANONICAL_ROLES)
def test_role_of_accepts_canonical_short_names(role: str) -> None:
    assert role_of(role) == role


@pytest.mark.parametrize(
    "family",
    ["general-purpose", "task-specific", "general_purpose", "task_specific"],
)
@pytest.mark.parametrize(
    "role, suffix",
    [
        ("argument_finder", "argument-finder"),
        ("argument_finder", "argument_finder"),
        ("argument_analyst", "argument-analyst"),
        ("argument_analyst", "argument_analyst"),
        ("finaliser", "finaliser"),
    ],
)
def test_role_of_accepts_full_config_names(
    family: str, role: str, suffix: str
) -> None:
    separator = "-" if "-" in family else "_"
    name = f"{family}{separator}{suffix}"
    assert role_of(name) == role


def test_role_of_accepts_mixed_hyphen_underscore_names() -> None:
    assert role_of("general-purpose_argument-finder") == "argument_finder"
    assert role_of("task_specific-argument-analyst") == "argument_analyst"
    assert role_of("general-purpose-finaliser") == "finaliser"


def test_role_of_is_case_insensitive() -> None:
    assert role_of("GENERAL-PURPOSE-ARGUMENT-FINDER") == "argument_finder"


@pytest.mark.parametrize(
    "name",
    [
        "general-purpose",
        "task-specific",
        "notargument_finder",
        "argument_finder_extra",
        "unknown-agent",
        "",
    ],
)
def test_role_of_rejects_unknown_names(name: str) -> None:
    with pytest.raises(ValueError, match="Accepted forms"):
        role_of(name)
