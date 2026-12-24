"""
Error-handling helpers for the multi-agent decomposition workflow.

Provides status constants, human-readable error formatting, and status
transition logic used by workflow nodes and delegation tooling.
"""

from __future__ import annotations

ERROR_STATUS_COMPLETED = "completed"
ERROR_STATUS_DEGRADED = "degraded"
ERROR_STATUS_ERROR = "error"


def format_error(node_name: str, subagent: str | None, exception: Exception) -> str:
    """
    Format a human-readable error string.

    The result is of the form ``node_name.subagent: ExceptionType — detail`` when a
    subagent is involved, otherwise ``node_name: ExceptionType — detail``.

    Example: ``argument_finder.claim_finder: TimeoutError — search timed out``
    """
    prefix = f"{node_name}.{subagent}" if subagent else node_name
    exception_name = type(exception).__name__
    detail = str(exception).strip()
    if detail:
        return f"{prefix}: {exception_name} — {detail}"
    return f"{prefix}: {exception_name}"


def transition_status(current: str, degraded: bool) -> str:
    """
    Return the next workflow status.

    Returns ``completed`` unless degradation occurred, in which case
    ``degraded`` is returned. An already ``error`` or ``degraded`` status is
    preserved (it is never upgraded back to completed).
    """
    if current in (ERROR_STATUS_ERROR, ERROR_STATUS_DEGRADED):
        return current
    if degraded:
        return ERROR_STATUS_DEGRADED
    return ERROR_STATUS_COMPLETED
