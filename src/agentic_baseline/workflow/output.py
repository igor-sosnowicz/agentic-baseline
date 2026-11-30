
"""
Output extraction and report saving for the workflow.

Reads ``final_report`` and ``report_answer`` from the final workflow state,
validates the report against the :class:`Report` schema, and persists it via
the :func:`save_report` tool. This function never raises: validation or save
failures are reported in the returned dict.
"""

from typing import Any

from agentic_baseline.reporting.schemas import Report
from agentic_baseline.tools.report import save_report as save_report_tool


def extract_and_save_output(
    final_state: dict,
    context: Any,
    logger: Any,
) -> dict:
    """
    Extract, validate, and save the final report from a workflow final state.

    Args:
        final_state: Final workflow state. Expected to contain
            ``final_report`` (report data) and ``report_answer`` (short
            answer string).
        context: :class:`RunContext` for the current run.
        logger: :class:`EventLogger` for monitoring events.

    Returns:
        Dict with keys:

        - ``report_id``: ID of the saved report (``None`` if not saved).
        - ``file_path``: Path of the saved report file (``None`` if not
          saved).
        - ``report_answer``: The ``report_answer`` from the final state.
        - ``validation_ok``: Whether the report validated and was saved.
        - ``validation_errors``: List of error messages, empty on success.
    """
    final_report = final_state.get("final_report")
    report_answer = final_state.get("report_answer")

    result: dict = {
        "report_id": None,
        "file_path": None,
        "report_answer": report_answer,
        "validation_ok": False,
        "validation_errors": [],
    }

    # Validate the report against the Report schema.
    try:
        report = Report.model_validate(final_report)
    except Exception as exc:  # noqa: BLE001 - report validation failures are reported, not raised
        message = str(exc)
        result["validation_errors"] = [message]
        logger.log(
            "report_validation_failed",
            run_id=getattr(context, "run_id", None),
            error=message,
        )
        return result

    # Persist the validated report via the save_report tool.
    # LangChain tools are Runnables: invoke them through .invoke(...) rather
    # than calling the object directly.
    try:
        storage_result = save_report_tool.invoke(
            {
                "title": report.title,
                "summary": report.summary,
                "findings": [finding.model_dump() for finding in report.findings],
                "arguments": [
                    argument.model_dump() for argument in report.arguments
                ],
                "relations": [relation.model_dump() for relation in report.relations],
                "sources": [source.model_dump() for source in report.sources],
            }
        )
        result["report_id"] = storage_result.get("report_id")
        result["file_path"] = storage_result.get("file_path")
        result["validation_ok"] = True
        logger.log(
            "report_saved",
            run_id=getattr(context, "run_id", None),
            report_id=result["report_id"],
            file_path=result["file_path"],
        )
    except Exception as exc:  # noqa: BLE001 - save failures are reported, not raised
        message = str(exc)
        result["validation_errors"] = [message]
        logger.log(
            "report_save_failed",
            run_id=getattr(context, "run_id", None),
            error=message,
        )

    return result
