"""Load the synthetic registry into CognoDB.

    python -m scripts.seed              # apply schema, wipe, load
    python -m scripts.seed --keep       # load without wiping (MERGE upserts)
    python -m scripts.seed --groups 40  # smaller dataset, for a quick check

Every write is a parameterised `UNWIND $rows AS row ... MERGE`, so the whole
load is a few dozen round trips rather than one per record. Batch size is
deliberately modest: the free c0 instance has 256 MB of RAM, and a single
enormous transaction is the fastest way to find its limit.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time
from typing import Any, Sequence

from app.config import ConfigurationError, get_settings
from app.db.driver import GraphClient
from scripts.dataset import Dataset, build_dataset
from scripts.schema import apply_schema

logger = logging.getLogger("seed")

BATCH_SIZE = 500
DELETE_BATCH = 2_000


# --------------------------------------------------------------------------
# Load statements
# --------------------------------------------------------------------------

LOAD_JURISDICTIONS = """
UNWIND $rows AS row
MERGE (j:Jurisdiction {code: row.code})
SET j.name = row.name, j.secrecyScore = row.secrecyScore
"""

LOAD_PROGRAMS = """
UNWIND $rows AS row
MERGE (s:SanctionsProgram {id: row.id})
SET s.name = row.name, s.authority = row.authority
"""

LOAD_ADDRESSES = """
UNWIND $rows AS row
MERGE (a:Address {id: row.id})
SET a.line = row.line, a.city = row.city, a.countryCode = row.countryCode
"""

LOAD_COMPANIES = """
UNWIND $rows AS row
MERGE (c:Company {id: row.id})
SET c.name = row.name,
    c.nameLower = row.nameLower,
    c.jurisdiction = row.jurisdiction,
    c.incorporatedOn = row.incorporatedOn,
    c.status = row.status,
    c.registryId = row.registryId
"""

LOAD_PEOPLE = """
UNWIND $rows AS row
MERGE (p:Person {id: row.id})
SET p.name = row.name,
    p.nameLower = row.nameLower,
    p.nationality = row.nationality,
    p.birthYear = row.birthYear,
    p.isPEP = row.isPEP
"""

LINK_INCORPORATED_IN = """
UNWIND $rows AS row
MATCH (c:Company {id: row.id})
MATCH (j:Jurisdiction {code: row.jurisdiction})
MERGE (c)-[:INCORPORATED_IN]->(j)
"""

# Split by owner label rather than matching a bare `(owner)`: uniqueness
# constraints are per-label, so an unlabelled match cannot use one.
LOAD_OWNERSHIP_BY_COMPANY = """
UNWIND $rows AS row
MATCH (owner:Company {id: row.ownerId})
MATCH (target:Company {id: row.companyId})
MERGE (owner)-[r:OWNS]->(target)
SET r.percentage = row.percentage, r.since = row.since, r.source = row.source
"""

LOAD_OWNERSHIP_BY_PERSON = """
UNWIND $rows AS row
MATCH (owner:Person {id: row.ownerId})
MATCH (target:Company {id: row.companyId})
MERGE (owner)-[r:OWNS]->(target)
SET r.percentage = row.percentage, r.since = row.since, r.source = row.source
"""

LOAD_OFFICERSHIPS = """
UNWIND $rows AS row
MATCH (p:Person {id: row.personId})
MATCH (c:Company {id: row.companyId})
MERGE (p)-[r:OFFICER_OF {role: row.role}]->(c)
SET r.appointedOn = row.appointedOn
"""

LOAD_SANCTIONS_COMPANY = """
UNWIND $rows AS row
MATCH (e:Company {id: row.entityId})
MATCH (prog:SanctionsProgram {id: row.programId})
MERGE (e)-[r:SANCTIONED_BY {programRef: row.programRef}]->(prog)
SET r.listedOn = row.listedOn
"""

LOAD_SANCTIONS_PERSON = """
UNWIND $rows AS row
MATCH (e:Person {id: row.entityId})
MATCH (prog:SanctionsProgram {id: row.programId})
MERGE (e)-[r:SANCTIONED_BY {programRef: row.programRef}]->(prog)
SET r.listedOn = row.listedOn
"""

LOAD_REGISTRATIONS = """
UNWIND $rows AS row
MATCH (c:Company {id: row.entityId})
MATCH (a:Address {id: row.addressId})
MERGE (c)-[:REGISTERED_AT]->(a)
"""

# Deleting everything in one transaction is how you exhaust 256 MB. Batched,
# and repeated until nothing is left.
DELETE_BATCH_QUERY = """
MATCH (n)
WITH n LIMIT $limit
DETACH DELETE n
RETURN count(n) AS deleted
"""


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------


async def _load(
    client: GraphClient, label: str, statement: str, rows: Sequence[dict[str, Any]]
) -> None:
    if not rows:
        return
    started = time.perf_counter()
    for offset in range(0, len(rows), BATCH_SIZE):
        await client.write(statement, {"rows": list(rows[offset : offset + BATCH_SIZE])})
    logger.info("  %-24s %6d rows in %5.2fs", label, len(rows), time.perf_counter() - started)


async def wipe(client: GraphClient) -> int:
    total = 0
    while True:
        records = await client.write(DELETE_BATCH_QUERY, {"limit": DELETE_BATCH})
        deleted = records[0]["deleted"] if records else 0
        total += deleted
        if deleted == 0:
            return total
        logger.info("  deleted %d nodes (%d total)", deleted, total)


async def load_dataset(client: GraphClient, data: Dataset) -> None:
    company_ids = {item["id"] for item in data.companies}
    person_ids = {item["id"] for item in data.people}

    await _load(client, "jurisdictions", LOAD_JURISDICTIONS, data.jurisdictions)
    await _load(client, "sanctions programmes", LOAD_PROGRAMS, data.programs)
    await _load(client, "addresses", LOAD_ADDRESSES, data.addresses)
    await _load(client, "companies", LOAD_COMPANIES, data.companies)
    await _load(client, "people", LOAD_PEOPLE, data.people)

    await _load(client, "INCORPORATED_IN", LINK_INCORPORATED_IN, data.companies)

    corporate_holdings = [r for r in data.ownership if r["ownerId"] in company_ids]
    personal_holdings = [r for r in data.ownership if r["ownerId"] in person_ids]
    _assert_partitioned(data.ownership, corporate_holdings, personal_holdings, "ownership")

    await _load(client, "OWNS (corporate)", LOAD_OWNERSHIP_BY_COMPANY, corporate_holdings)
    await _load(client, "OWNS (individual)", LOAD_OWNERSHIP_BY_PERSON, personal_holdings)
    await _load(client, "OFFICER_OF", LOAD_OFFICERSHIPS, data.officerships)

    company_sanctions = [r for r in data.sanctions if r["entityId"] in company_ids]
    person_sanctions = [r for r in data.sanctions if r["entityId"] in person_ids]
    _assert_partitioned(data.sanctions, company_sanctions, person_sanctions, "sanctions")

    await _load(client, "SANCTIONED_BY (co)", LOAD_SANCTIONS_COMPANY, company_sanctions)
    await _load(client, "SANCTIONED_BY (person)", LOAD_SANCTIONS_PERSON, person_sanctions)
    await _load(client, "REGISTERED_AT", LOAD_REGISTRATIONS, data.registrations)


def _assert_partitioned(
    source: Sequence[dict[str, Any]],
    first: Sequence[dict[str, Any]],
    second: Sequence[dict[str, Any]],
    label: str,
) -> None:
    """Fail loudly if a row references an entity that was never created.

    Splitting by label silently drops rows that match neither, which would show
    up much later as a missing edge in the UI rather than as an error here.
    """
    if len(first) + len(second) != len(source):
        missing = len(source) - len(first) - len(second)
        raise RuntimeError(
            f"{missing} {label} row(s) reference an unknown entity id. "
            "The dataset is inconsistent; refusing to load a partial graph."
        )


async def run(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    try:
        settings = get_settings()
    except ConfigurationError as exc:
        logger.error("%s", exc)
        return 2

    data = build_dataset(background_groups=args.groups)
    logger.info("Built dataset: %s\n", data.summary())

    client = GraphClient(settings)
    await client.connect()

    connected, error = await client.verify()
    if not connected:
        logger.error(
            "Cannot reach CognoDB at %s\n  %s\n\n"
            "Check the instance is running in the CognoDB console and that "
            "COGNODB_URI / COGNODB_PASSWORD in .env are correct.",
            settings.redacted_uri(),
            error,
        )
        await client.close()
        return 1

    try:
        logger.info("Applying schema...")
        applied, failures = await apply_schema(client)
        logger.info("  %d statement(s) applied", applied)
        for failure in failures:
            logger.warning("  FAILED %s", failure)

        if not args.keep:
            logger.info("\nClearing existing data...")
            removed = await wipe(client)
            logger.info("  removed %d nodes", removed)

        logger.info("\nLoading...")
        started = time.perf_counter()
        await load_dataset(client, data)
        logger.info("\nDone in %.1fs.", time.perf_counter() - started)
    finally:
        await client.close()

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the CognoDB instance.")
    parser.add_argument(
        "--keep",
        action="store_true",
        help="Do not delete existing data first. Loads are MERGE-based, so this upserts.",
    )
    parser.add_argument(
        "--groups",
        type=int,
        default=None,
        help="Number of generated background ownership groups. Lower is faster.",
    )
    args = parser.parse_args()

    if args.groups is None:
        from scripts.dataset import BACKGROUND_GROUPS

        args.groups = BACKGROUND_GROUPS

    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
