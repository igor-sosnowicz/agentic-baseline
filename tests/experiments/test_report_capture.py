"""Unit tests for saved-report capture from ``events.jsonl``.

Covers :func:`agentic_baseline.experiments.orchestrator._extract_saved_report`,
which lets single-agent runs record the report persisted by the
``save_report`` tool. No API calls are made.
"""

import json
from pathlib import Path

from agentic_baseline.experiments.orchestrator import _extract_saved_report


def _write_events(path: Path, events: list[dict]) -> Path:
    with path.open("w", encoding="utf-8") as file:
        for event in events:
            file.write(json.dumps(event) + "\n")
    return path


def _tool_end(output: object, tool_name: str = "save_report") -> dict:
    return {"event_type": "tool_end", "tool_name": tool_name, "output": output}


def test_extract_saved_report_valid_tool_end_payload(tmp_path: Path) -> None:
    payload = {
        "status": "saved",
        "report_id": "5f0c2f1e-aaaa-bbbb-cccc-1234567890ab",
        "file_path": "/tmp/reports/report.json",
    }
    events_path = _write_events(
        tmp_path / "events.jsonl",
        [_tool_end(json.dumps(payload))],
    )

    assert _extract_saved_report(events_path) == {
        "report_id": payload["report_id"],
        "report_path": payload["file_path"],
    }


def test_extract_saved_report_python_repr_payload(tmp_path: Path) -> None:
    """The callback handler logs ``str(output)``, which is a Python repr."""
    payload = {
        "status": "saved",
        "report_id": "repr-report-id",
        "file_path": "/tmp/reports/repr.json",
    }
    events_path = _write_events(
        tmp_path / "events.jsonl",
        [_tool_end(str(payload))],
    )

    assert _extract_saved_report(events_path) == {
        "report_id": "repr-report-id",
        "report_path": "/tmp/reports/repr.json",
    }


def test_extract_saved_report_no_match(tmp_path: Path) -> None:
    events_path = _write_events(
        tmp_path / "events.jsonl",
        [
            {"event_type": "experiment_start", "task": "hello"},
            _tool_end(json.dumps({"status": "ok", "documents": []})),
            {"event_type": "model_end", "usage": {}},
        ],
    )

    assert _extract_saved_report(events_path) is None


def test_extract_saved_report_malformed_json_lines(tmp_path: Path) -> None:
    events_path = tmp_path / "events.jsonl"
    events_path.write_text(
        "\n".join(
            [
                "not json at all",
                '{"event_type": "tool_end", "output": ',
                json.dumps(_tool_end("still-not-a-dict")),
                json.dumps(
                    _tool_end(
                        json.dumps(
                            {
                                "status": "saved",
                                "report_id": "valid-after-garbage",
                                "file_path": "/tmp/reports/valid.json",
                            }
                        )
                    )
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    assert _extract_saved_report(events_path) == {
        "report_id": "valid-after-garbage",
        "report_path": "/tmp/reports/valid.json",
    }


def test_extract_saved_report_last_call_wins(tmp_path: Path) -> None:
    events_path = _write_events(
        tmp_path / "events.jsonl",
        [
            _tool_end(
                json.dumps(
                    {
                        "status": "saved",
                        "report_id": "first-report",
                        "file_path": "/tmp/reports/first.json",
                    }
                )
            ),
            _tool_end(
                json.dumps(
                    {
                        "status": "saved",
                        "report_id": "second-report",
                        "file_path": "/tmp/reports/second.json",
                    }
                )
            ),
        ],
    )

    assert _extract_saved_report(events_path) == {
        "report_id": "second-report",
        "report_path": "/tmp/reports/second.json",
    }


def test_extract_saved_report_missing_file(tmp_path: Path) -> None:
    assert _extract_saved_report(tmp_path / "does-not-exist.jsonl") is None


def test_extract_saved_report_ignores_non_save_report_tool(tmp_path: Path) -> None:
    events_path = _write_events(
        tmp_path / "events.jsonl",
        [
            _tool_end(
                json.dumps(
                    {
                        "status": "saved",
                        "report_id": "not-a-report",
                        "file_path": "/tmp/other.json",
                    }
                ),
                tool_name="search_documents",
            )
        ],
    )

    assert _extract_saved_report(events_path) is None


def test_extract_saved_report_correlates_tool_start_by_run_id(
    tmp_path: Path,
) -> None:
    """``tool_end`` has no tool_name; correlate with ``tool_start``."""
    events_path = _write_events(
        tmp_path / "events.jsonl",
        [
            {
                "event_type": "tool_start",
                "callback_run_id": "cb-1",
                "tool_name": "search_documents",
            },
            {
                "event_type": "tool_end",
                "callback_run_id": "cb-1",
                "output": json.dumps(
                    {"status": "saved", "report_id": "wrong", "file_path": "/x"}
                ),
            },
            {
                "event_type": "tool_start",
                "callback_run_id": "cb-2",
                "tool_name": "save_report",
            },
            {
                "event_type": "tool_end",
                "callback_run_id": "cb-2",
                "output": json.dumps(
                    {
                        "status": "saved",
                        "report_id": "right-report",
                        "file_path": "/tmp/reports/right.json",
                    }
                ),
            },
        ],
    )

    assert _extract_saved_report(events_path) == {
        "report_id": "right-report",
        "report_path": "/tmp/reports/right.json",
    }
