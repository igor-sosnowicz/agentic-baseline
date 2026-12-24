# Ruff's TRY004 suggests TypeError for type checks, but the public loader API
# deliberately reports malformed datasets as ValueError.
# ruff: noqa: TRY004
"""Golden Dataset loading and validation for the Contradictor benchmark.

The upstream Contradictor project expands each annotated argument into one
"golden argument" per ``(argument, evidence)`` row.  An argument is therefore
identified by the pair ``(evidence, claim)`` and an argument pair by the
undirected (sorted) tuple of two such keys.

The annotation file consumed here is the upstream ``argument-annotations.json``
format::

    {
        "version": "v1",
        "arguments": [
            {
                "id": 1,
                "claim": {"text": "..."},
                "evidence": [{"text": "..."}, ...],
            },
            ...
        ],
        "relations": [{"a": 1, "b": 2}, ...],
    }

``relations`` may also use the explicit ``source_argument_id`` /
``target_argument_id`` spelling.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

# An argument is identified by (evidence, claim), matching upstream.
ArgumentKey = tuple[str, str]
# Argument pairs are undirected.
PairKey = tuple[ArgumentKey, ArgumentKey]


class GoldenArgumentRow(BaseModel):
    """One ``(argument, evidence)`` row from the golden dataset."""

    model_config = ConfigDict(extra="forbid")

    argument_id: int = Field(
        description="Annotation argument ID the row was expanded from.",
    )
    claim: str = Field(description="Claim text of the annotated argument.")
    evidence: str = Field(description="Evidence text for this row.")

    @property
    def key(self) -> ArgumentKey:
        """Return the benchmark identity of this row."""
        return (self.evidence, self.claim)


class GoldenDataset(BaseModel):
    """A loaded and expanded golden dataset."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1)
    arguments: list[GoldenArgumentRow] = Field(default_factory=list)
    pairs: frozenset[PairKey] = Field(default_factory=frozenset)

    @classmethod
    def from_annotation_dict(cls, data: dict) -> GoldenDataset:
        """Build an expanded dataset from an upstream annotation mapping.

        Args:
            data: Parsed contents of ``argument-annotations.json``.

        Raises:
            ValueError: If the mapping is not a valid golden annotation.
        """
        if not isinstance(data, dict):
            raise ValueError("Golden dataset must be a JSON object.")

        version = data.get("version")
        if not isinstance(version, str) or not version.strip():
            raise ValueError(
                "Golden dataset is missing a non-empty string 'version'."
            )

        raw_arguments = data.get("arguments")
        if not isinstance(raw_arguments, list):
            raise ValueError(
                "Golden dataset 'arguments' must be a list."
            )

        rows: list[GoldenArgumentRow] = []
        rows_by_id: dict[int, list[ArgumentKey]] = {}
        seen_ids: set[int] = set()

        for index, item in enumerate(raw_arguments):
            if not isinstance(item, dict):
                raise ValueError(
                    f"Golden dataset argument at index {index} must be an object."
                )

            argument_id = item.get("id")
            if (
                not isinstance(argument_id, int)
                or isinstance(argument_id, bool)
            ):
                raise ValueError(
                    f"Golden dataset argument at index {index} is missing an "
                    "integer 'id'."
                )
            if argument_id in seen_ids:
                raise ValueError(
                    f"Duplicate golden argument id: {argument_id}."
                )
            seen_ids.add(argument_id)

            claim_obj = item.get("claim")
            if not isinstance(claim_obj, dict):
                raise ValueError(
                    f"Golden argument {argument_id} is missing a 'claim' object."
                )
            claim = claim_obj.get("text")
            if not isinstance(claim, str) or not claim.strip():
                raise ValueError(
                    f"Golden argument {argument_id} is missing non-empty "
                    "'claim.text'."
                )

            evidence_items = item.get("evidence")
            if not isinstance(evidence_items, list):
                raise ValueError(
                    f"Golden argument {argument_id} is missing an 'evidence' "
                    "list."
                )

            argument_rows: list[GoldenArgumentRow] = []
            for evidence_index, evidence_obj in enumerate(evidence_items):
                if not isinstance(evidence_obj, dict):
                    raise ValueError(
                        f"Golden argument {argument_id} evidence at index "
                        f"{evidence_index} must be an object."
                    )
                evidence = evidence_obj.get("text")
                if not isinstance(evidence, str) or not evidence.strip():
                    raise ValueError(
                        f"Golden argument {argument_id} evidence at index "
                        f"{evidence_index} is missing non-empty 'text'."
                    )
                argument_rows.append(
                    GoldenArgumentRow(
                        argument_id=argument_id,
                        claim=claim,
                        evidence=evidence,
                    )
                )

            rows.extend(argument_rows)
            rows_by_id[argument_id] = [row.key for row in argument_rows]

        raw_relations = data.get("relations", [])
        if not isinstance(raw_relations, list):
            raise ValueError(
                "Golden dataset 'relations' must be a list."
            )

        pairs: set[PairKey] = set()
        for index, relation in enumerate(raw_relations):
            if not isinstance(relation, dict):
                raise ValueError(
                    f"Golden dataset relation at index {index} must be an object."
                )

            left_id = _relation_endpoint(
                relation, ("a", "source_argument_id")
            )
            right_id = _relation_endpoint(
                relation, ("b", "target_argument_id")
            )

            if left_id is None or right_id is None:
                raise ValueError(
                    f"Golden dataset relation at index {index} must contain "
                    "integer 'a' and 'b' argument ids."
                )
            if left_id not in rows_by_id or right_id not in rows_by_id:
                raise ValueError(
                    f"Golden dataset relation at index {index} references an "
                    f"unknown argument id: ({left_id}, {right_id})."
                )

            for left in rows_by_id[left_id]:
                for right in rows_by_id[right_id]:
                    pairs.add(_pair_key(left, right))

        return cls(
            version=version,
            arguments=rows,
            pairs=frozenset(pairs),
        )


def _relation_endpoint(
    relation: dict, keys: tuple[str, str]
) -> int | None:
    """Return the first integer endpoint found under ``keys``."""
    for key in keys:
        value = relation.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _pair_key(left: ArgumentKey, right: ArgumentKey) -> PairKey:
    """Return the undirected key for two argument keys."""
    first, second = sorted((left, right))
    return (first, second)


def load_golden_dataset(path: Path) -> GoldenDataset:
    """Load and expand a golden annotation file from disk.

    Args:
        path: Path to ``argument-annotations.json``.

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        ValueError: If ``path`` is not a file or contains invalid annotations.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"Golden dataset file does not exist: {path}"
        )
    if not path.is_file():
        raise ValueError(f"Golden dataset path is not a file: {path}")

    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ValueError(
            f"Could not read golden dataset file: {path}"
        ) from error

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Golden dataset file is not valid JSON: {path}: {error}"
        ) from error

    return GoldenDataset.from_annotation_dict(data)
