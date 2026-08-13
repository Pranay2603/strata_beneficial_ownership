"""Entity lookup: search, company and person profiles, dataset statistics."""

from __future__ import annotations

import asyncio
from typing import Any

from app.db.driver import GraphClient
from app.errors import NotFoundError
from app.graph import queries
from app.graph.mappers import records_to_dicts, round_percentage
from app.schemas.responses import (
    Address,
    CompanyProfile,
    DatasetStats,
    DirectOwner,
    EntitySummary,
    Holding,
    Officer,
    PersonProfile,
    Sanction,
)


class RiskFlags:
    """Sanction and PEP status for a single entity."""

    __slots__ = ("is_pep", "sanctions")

    def __init__(self, is_pep: bool = False, sanctions: list[Sanction] | None = None) -> None:
        self.is_pep = is_pep
        self.sanctions = sanctions or []

    @property
    def is_sanctioned(self) -> bool:
        return bool(self.sanctions)


async def fetch_risk_flags(client: GraphClient, ids: list[str]) -> dict[str, RiskFlags]:
    """Sanction/PEP status for a set of entity ids, keyed by id.

    Looked up in one batched call rather than per node: the traversal queries
    return the structure, this decorates it, and the pair is two round trips
    instead of one per entity.
    """
    unique_ids = sorted(set(ids))
    if not unique_ids:
        return {}

    records = await client.read(queries.RISK_FLAGS_FOR_ENTITIES, {"ids": unique_ids})
    flags: dict[str, RiskFlags] = {}
    for row in records_to_dicts(records):
        sanctions = [
            Sanction(
                program_id=item.get("programId"),
                program=item.get("program"),
                authority=item.get("authority"),
                listed_on=item.get("listedOn"),
                reference=item.get("reference"),
            )
            for item in row.get("sanctions") or []
            if item
        ]
        flags[row["id"]] = RiskFlags(is_pep=bool(row.get("isPEP")), sanctions=sanctions)
    return flags


async def search_entities(client: GraphClient, query: str, limit: int) -> list[EntitySummary]:
    normalised = query.strip().lower()
    if not normalised:
        return []
    records = await client.read(
        queries.SEARCH_ENTITIES, {"q": normalised, "limit": limit}
    )
    return [EntitySummary.model_validate(row) for row in records_to_dicts(records)]


async def get_company_profile(client: GraphClient, company_id: str) -> CompanyProfile:
    profile_records, owner_records, officer_records, holding_records, flags = (
        await asyncio.gather(
            client.read(queries.COMPANY_PROFILE, {"company_id": company_id}),
            client.read(queries.DIRECT_OWNERS, {"company_id": company_id}),
            client.read(queries.OFFICERS_OF_COMPANY, {"company_id": company_id}),
            client.read(queries.DIRECT_HOLDINGS, {"entity_id": company_id}),
            fetch_risk_flags(client, [company_id]),
        )
    )

    rows = records_to_dicts(profile_records)
    if not rows:
        raise NotFoundError(f"No company found with id {company_id!r}.")
    row = rows[0]

    return CompanyProfile(
        id=row["id"],
        name=row["name"],
        jurisdiction_code=row.get("jurisdictionCode"),
        jurisdiction_name=row.get("jurisdictionName"),
        jurisdiction_secrecy_score=row.get("jurisdictionSecrecyScore"),
        incorporated_on=row.get("incorporatedOn"),
        status=row.get("status"),
        registry_id=row.get("registryId"),
        address=_address_from(row),
        direct_owners=[
            DirectOwner(
                id=item["id"],
                name=item["name"],
                type=item["type"],
                percentage=round_percentage(item["percentage"]),
                since=item.get("since"),
                source=item.get("source"),
            )
            for item in records_to_dicts(owner_records)
        ],
        officers=[
            Officer(
                id=item["id"],
                name=item["name"],
                role=item["role"],
                appointed_on=item.get("appointedOn"),
                is_pep=bool(item.get("isPEP")),
            )
            for item in records_to_dicts(officer_records)
        ],
        holdings=[
            Holding(
                id=item["id"],
                name=item["name"],
                jurisdiction=item.get("jurisdiction"),
                percentage=round_percentage(item["percentage"]),
            )
            for item in records_to_dicts(holding_records)
        ],
        sanctions=flags.get(company_id, RiskFlags()).sanctions,
    )


async def get_person_profile(client: GraphClient, person_id: str) -> PersonProfile:
    profile_records, holding_records, flags = await asyncio.gather(
        client.read(queries.PERSON_PROFILE, {"person_id": person_id}),
        client.read(queries.DIRECT_HOLDINGS, {"entity_id": person_id}),
        fetch_risk_flags(client, [person_id]),
    )

    rows = records_to_dicts(profile_records)
    if not rows:
        raise NotFoundError(f"No person found with id {person_id!r}.")
    row = rows[0]

    return PersonProfile(
        id=row["id"],
        name=row["name"],
        nationality=row.get("nationality"),
        birth_year=row.get("birthYear"),
        is_pep=bool(row.get("isPEP")),
        address=_address_from(row),
        holdings=[
            Holding(
                id=item["id"],
                name=item["name"],
                jurisdiction=item.get("jurisdiction"),
                percentage=round_percentage(item["percentage"]),
            )
            for item in records_to_dicts(holding_records)
        ],
        sanctions=flags.get(person_id, RiskFlags()).sanctions,
    )


async def get_dataset_stats(client: GraphClient) -> DatasetStats:
    records = await client.read(queries.DATASET_STATS)
    rows = records_to_dicts(records)
    if not rows:
        return DatasetStats(
            companies=0, people=0, ownership_edges=0, officerships=0, sanctioned_entities=0
        )
    row = rows[0]
    return DatasetStats(
        companies=row["companies"],
        people=row["people"],
        ownership_edges=row["ownershipEdges"],
        officerships=row["officerships"],
        sanctioned_entities=row["sanctionedEntities"],
    )


def _address_from(row: dict[str, Any]) -> Address | None:
    if not row.get("addressLine"):
        return None
    return Address(
        id=row.get("addressId"),
        line=row.get("addressLine"),
        city=row.get("addressCity"),
        country_code=row.get("addressCountry"),
    )
