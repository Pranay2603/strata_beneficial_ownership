"""Constraints and indexes.

Uniqueness constraints are what make `MERGE` on `id` an upsert rather than a
source of duplicates, and they give the planner an index to seek on — every
lookup in this application starts from an `id`, a `code`, or a `nameLower`.

Applied statement by statement and tolerant of individual failures: CognoDB is
not Neo4j, and if one DDL form is unsupported the rest should still be created.
A statement that fails is reported rather than swallowed.
"""

from __future__ import annotations

import logging

from app.db.driver import GraphClient

logger = logging.getLogger(__name__)

CONSTRAINTS: list[tuple[str, str]] = [
    (
        "company_id_unique",
        "CREATE CONSTRAINT company_id_unique IF NOT EXISTS "
        "FOR (c:Company) REQUIRE c.id IS UNIQUE",
    ),
    (
        "person_id_unique",
        "CREATE CONSTRAINT person_id_unique IF NOT EXISTS "
        "FOR (p:Person) REQUIRE p.id IS UNIQUE",
    ),
    (
        "jurisdiction_code_unique",
        "CREATE CONSTRAINT jurisdiction_code_unique IF NOT EXISTS "
        "FOR (j:Jurisdiction) REQUIRE j.code IS UNIQUE",
    ),
    (
        "program_id_unique",
        "CREATE CONSTRAINT program_id_unique IF NOT EXISTS "
        "FOR (s:SanctionsProgram) REQUIRE s.id IS UNIQUE",
    ),
    (
        "address_id_unique",
        "CREATE CONSTRAINT address_id_unique IF NOT EXISTS "
        "FOR (a:Address) REQUIRE a.id IS UNIQUE",
    ),
]

# `nameLower` is a denormalised lowercase copy of `name`, indexed so that search
# seeks rather than scans. Case-insensitive matching on `name` itself could not
# use an index at all.
INDEXES: list[tuple[str, str]] = [
    (
        "company_name_lower",
        "CREATE INDEX company_name_lower IF NOT EXISTS FOR (c:Company) ON (c.nameLower)",
    ),
    (
        "person_name_lower",
        "CREATE INDEX person_name_lower IF NOT EXISTS FOR (p:Person) ON (p.nameLower)",
    ),
    (
        "company_jurisdiction",
        "CREATE INDEX company_jurisdiction IF NOT EXISTS FOR (c:Company) ON (c.jurisdiction)",
    ),
]


async def apply_schema(client: GraphClient) -> tuple[int, list[str]]:
    """Create every constraint and index. Returns (applied, failures)."""
    applied = 0
    failures: list[str] = []

    for name, statement in CONSTRAINTS + INDEXES:
        try:
            await client.write(statement)
        except Exception as exc:  # noqa: BLE001 - report and continue
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
            logger.warning("Could not apply %s: %s", name, exc)
        else:
            applied += 1
            logger.info("Applied %s", name)

    return applied, failures
