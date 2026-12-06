"""Typed records for dataset identity, schema, artifacts, and provenance.

Observation dates live inside rows. Publication and retrieval times are unknown
unless a source states them. Filesystem mtimes are not publication times.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


class ContractError(ValueError):
    """A dataset contract is internally inconsistent."""


def _token(value: str, label: str) -> str:
    if not value or any(character.isupper() or character.isspace() for character in value):
        raise ContractError(f"{label} must be a lowercase token")
    allowed = set("abcdefghijklmnopqrstuvwxyz0123456789._-")
    if any(character not in allowed for character in value):
        raise ContractError(f"{label} contains unsupported characters")
    return value


@dataclass(frozen=True)
class ColumnSpec:
    name: str
    unit: str
    description: str

    def __post_init__(self) -> None:
        if not self.name or not self.unit or not self.description:
            raise ContractError(f"column {self.name!r} needs a name, unit, and description")


@dataclass(frozen=True)
class SchemaSpec:
    schema_version: str
    frequency: str
    observation_field: str
    columns: tuple[ColumnSpec, ...]

    def __post_init__(self) -> None:
        _token(self.schema_version, "schema_version")
        if self.frequency not in {"daily", "monthly", "event"}:
            raise ContractError(f"unsupported frequency {self.frequency}")
        names = [column.name for column in self.columns]
        if len(names) != len(set(names)):
            raise ContractError("duplicate column names")
        if self.observation_field not in names:
            raise ContractError("observation field is not a column")

    @property
    def column_names(self) -> tuple[str, ...]:
        return tuple(column.name for column in self.columns)


@dataclass(frozen=True)
class SourceIdentity:
    """Who produced the bytes, distinct from the dataset that interprets them."""

    source_name: str
    distributor: str
    local_relative_path: str
    documentation_url: str | None = None

    def __post_init__(self) -> None:
        if not self.source_name or not self.distributor:
            raise ContractError("source identity is incomplete")
        parts = self.local_relative_path.split("/")
        if not parts or any(part in {"", ".", ".."} for part in parts):
            raise ContractError(f"unsafe relative path: {self.local_relative_path}")
        if self.local_relative_path.startswith("/"):
            raise ContractError("source path must be relative")


@dataclass(frozen=True)
class DatasetDefinition:
    dataset_id: str
    description: str
    source: SourceIdentity
    schema: SchemaSpec
    adapter: str
    parser_version: str
    # These stay None. They are not filled from filesystem metadata.
    publication_time: datetime | None = None
    retrieval_time: datetime | None = None

    def __post_init__(self) -> None:
        _token(self.dataset_id, "dataset_id")
        if self.publication_time is not None or self.retrieval_time is not None:
            raise ContractError("phase 1 does not invent publication or retrieval times")
        if not self.parser_version:
            raise ContractError("parser version is required")

    @property
    def transformation_id(self) -> str:
        return f"{self.parser_version}:{self.adapter}:{self.schema.schema_version}"

    @property
    def frequency(self) -> str:
        return self.schema.frequency


@dataclass(frozen=True)
class VersionRecord:
    version_id: str
    dataset_id: str
    version_number: int
    raw_hash: str
    normalized_hash: str
    transformation_id: str
    parser_version: str
    schema_version: str
    frequency: str
    row_count: int
    coverage_start: str
    coverage_end: str
    publication_time: str | None
    retrieval_time: str | None
    ingested_at: str


@dataclass(frozen=True)
class IngestionResult:
    dataset_id: str
    status: str
    parsed: bool
    created_new_version: bool
    raw_retained: bool
    raw_hash: str | None = None
    normalized_hash: str | None = None
    version_id: str | None = None
    version_number: int | None = None
    row_count: int | None = None
    coverage_start: str | None = None
    coverage_end: str | None = None
    frequency: str | None = None
    publication_time: str | None = None
    retrieval_time: str | None = None
    ingested_at: str | None = None
    error: str | None = None
    elapsed_seconds: float = 0.0
    notes: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, object]:
        return {
            "dataset_id": self.dataset_id,
            "status": self.status,
            "parsed": self.parsed,
            "created_new_version": self.created_new_version,
            "raw_retained": self.raw_retained,
            "raw_hash": self.raw_hash,
            "normalized_hash": self.normalized_hash,
            "version_id": self.version_id,
            "version_number": self.version_number,
            "row_count": self.row_count,
            "coverage_start": self.coverage_start,
            "coverage_end": self.coverage_end,
            "frequency": self.frequency,
            "publication_time": self.publication_time,
            "retrieval_time": self.retrieval_time,
            "ingested_at": self.ingested_at,
            "error": self.error,
            "elapsed_seconds": self.elapsed_seconds,
            "notes": list(self.notes),
        }
