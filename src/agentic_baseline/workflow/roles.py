"""Canonical workflow roles for agent configuration names.

The workflow field maps (:data:`NODE_FIELD_MAP`) and the low-level subagent
map (:data:`SUBAGENTS_MAP`) are keyed by canonical short roles
(``argument_finder``, ``argument_analyst``, ``finaliser``), while the variant
registry passes full agent configuration names such as
``general-purpose-argument-finder``. :func:`role_of` normalises either form to
the canonical role so every lookup uses a single vocabulary.
"""

from __future__ import annotations

#: Canonical roles used as keys in the workflow maps.
CANONICAL_ROLES: tuple[str, ...] = (
    "argument_finder",
    "argument_analyst",
    "finaliser",
)

_ACCEPTED_FORMS = (
    "argument_finder (or <family>-argument-finder / <family>_argument_finder), "
    "argument_analyst (or <family>-argument-analyst / <family>_argument_analyst), "
    "finaliser (or <family>-finaliser / <family>_finaliser)"
)


def _normalise(name: str) -> str:
    """Lowercase a name and treat hyphens and underscores as equivalent."""
    return name.strip().lower().replace("-", "_")


def role_of(name: str) -> str:
    """
    Return the canonical role for an agent configuration name.

    Accepts both the short canonical forms (``argument_finder``,
    ``argument_analyst``, ``finaliser``) and any configuration name ending in
    one of those roles, for example ``general-purpose-argument-finder`` or
    ``task_specific_finaliser``. Hyphens and underscores are interchangeable.

    Args:
        name: Agent configuration name or short role name.

    Returns:
        One of :data:`CANONICAL_ROLES`.

    Raises:
        ValueError: If ``name`` does not resolve to a known role.
    """
    if not isinstance(name, str):
        raise ValueError(
            f"Cannot resolve role from {name!r}: expected a string. "
            f"Accepted forms: {_ACCEPTED_FORMS}"
        )

    normalised = _normalise(name)
    for role in CANONICAL_ROLES:
        if normalised == role or normalised.endswith(f"_{role}"):
            return role

    raise ValueError(
        f"Unknown workflow role for agent name {name!r}. "
        f"Accepted forms: {_ACCEPTED_FORMS}"
    )
