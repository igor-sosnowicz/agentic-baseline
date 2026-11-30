import pytest

from agentic_baseline.knowledge import local_files


def _set_documents_dir(monkeypatch, tmp_path):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir()
    monkeypatch.setattr(
        local_files,
        "DOCUMENTS_DIRECTORY",
        documents_dir,
    )
    return documents_dir


def test_multi_word_query_matches_tokens_spread_across_content(
    monkeypatch,
    tmp_path,
):
    documents_dir = _set_documents_dir(monkeypatch, tmp_path)

    (documents_dir / "essay.txt").write_text(
        "An argument about religion and its relationship with science.",
        encoding="utf-8",
    )
    (documents_dir / "unrelated.txt").write_text(
        "A note about cooking.",
        encoding="utf-8",
    )

    results = local_files.search_documents("religion science argument")

    assert [result["name"] for result in results] == ["essay.txt"]


def test_single_word_query_behavior_is_unchanged(monkeypatch, tmp_path):
    documents_dir = _set_documents_dir(monkeypatch, tmp_path)

    (documents_dir / "alpha.txt").write_text(
        "Alpha appears here.",
        encoding="utf-8",
    )
    (documents_dir / "beta.txt").write_text(
        "Beta appears here.",
        encoding="utf-8",
    )

    results = local_files.search_documents("alpha")

    assert [result["name"] for result in results] == ["alpha.txt"]


def test_missing_single_token_returns_no_results(monkeypatch, tmp_path):
    documents_dir = _set_documents_dir(monkeypatch, tmp_path)

    (documents_dir / "essay.txt").write_text(
        "An argument about religion.",
        encoding="utf-8",
    )

    assert local_files.search_documents("xylophone") == []


@pytest.mark.parametrize("query", ["", "   ", "\n\t "])
def test_empty_query_raises_value_error(monkeypatch, tmp_path, query):
    _set_documents_dir(monkeypatch, tmp_path)

    with pytest.raises(ValueError, match="Search query cannot be empty."):
        local_files.search_documents(query)


def test_results_are_deterministic_across_repeated_calls(
    monkeypatch,
    tmp_path,
):
    documents_dir = _set_documents_dir(monkeypatch, tmp_path)

    for name in ["zeta.txt", "alpha.txt", "middle.txt"]:
        (documents_dir / name).write_text(
            "Shared topic discussed in this document.",
            encoding="utf-8",
        )

    first = local_files.search_documents("shared topic")
    second = local_files.search_documents("shared topic")
    third = local_files.search_documents("shared topic")

    assert first == second == third
    assert [result["path"] for result in first] == [
        "alpha.txt",
        "middle.txt",
        "zeta.txt",
    ]


def test_multi_token_query_matches_filename(monkeypatch, tmp_path):
    documents_dir = _set_documents_dir(monkeypatch, tmp_path)

    (documents_dir / "religion-science-argument.md").write_text(
        "No matching words in the body.",
        encoding="utf-8",
    )
    (documents_dir / "other.txt").write_text(
        "Nothing relevant here.",
        encoding="utf-8",
    )

    results = local_files.search_documents("religion science argument")

    assert [result["name"] for result in results] == [
        "religion-science-argument.md"
    ]
