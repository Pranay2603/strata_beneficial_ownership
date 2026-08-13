"""Conversion from driver-native values to JSON-serialisable Python.

The Neo4j driver returns its own temporal types (``neo4j.time.Date``,
``DateTime``, ``Duration``) and graph types (``Node``, ``Relationship``). None
of them are JSON-serialisable, and a ``Date`` reaching the response encoder is
a 500 that only appears once a date property is populated. Everything crossing
out of ``app.graph`` passes through here first.
"""

from __future__ import annotations

from typing import Any

from neo4j.graph import Node, Relationship
from neo4j.time import Date, DateTime, Duration, Time


def to_jsonable(value: Any) -> Any:
    """Recursively convert driver values into JSON-safe primitives."""
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, (Date, DateTime, Time)):
        return value.iso_format()
    if isinstance(value, Duration):
        return str(value)
    if isinstance(value, Node):
        return {"id": value.get("id"), "labels": list(value.labels), **_props(value)}
    if isinstance(value, Relationship):
        return {"type": value.type, **_props(value)}
    if isinstance(value, dict):
        return {key: to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [to_jsonable(item) for item in value]
    return str(value)


def _props(entity: Node | Relationship) -> dict[str, Any]:
    return {key: to_jsonable(val) for key, val in dict(entity).items()}


def record_to_dict(record: Any) -> dict[str, Any]:
    return {key: to_jsonable(value) for key, value in record.items()}


def records_to_dicts(records: list[Any]) -> list[dict[str, Any]]:
    return [record_to_dict(record) for record in records]


def round_percentage(value: float | None, places: int = 2) -> float:
    """Round a percentage for display.

    Chained percentages produce values like 12.000000000000002. Rounding at the
    boundary keeps the API output stable and the UI free of noise, while the
    arithmetic upstream stays in full precision.
    """
    if value is None:
        return 0.0
    return round(float(value), places)
