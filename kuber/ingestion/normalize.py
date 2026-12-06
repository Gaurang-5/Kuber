"""Turn parsed rows into a canonical CSV. This is the normalized artifact."""

from __future__ import annotations

import csv
import io

from kuber.ingestion.contracts import ColumnSpec, ContractError


def canonical_csv(rows: list[dict[str, object]], columns: tuple[ColumnSpec, ...]) -> bytes:
    names = [column.name for column in columns]
    if not rows:
        raise ContractError("refusing to publish an empty normalized table")
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=names, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    for index, row in enumerate(rows):
        if set(row) != set(names):
            raise ContractError(f"row {index} columns {sorted(row)} != {names}")
        writer.writerow({name: "" if row[name] is None else row[name] for name in names})
    return buffer.getvalue().encode("utf-8")


def coverage(rows: list[dict[str, object]], field: str) -> tuple[str, str]:
    values = [str(row[field]) for row in rows if str(row[field]).strip()]
    if not values:
        raise ContractError(f"no observation values in {field}")
    return values[0], values[-1]
