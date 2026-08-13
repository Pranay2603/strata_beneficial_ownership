"""Cross-entity analysis: shared control, shared addresses, circular holdings."""

from __future__ import annotations

import asyncio

from app.db.driver import GraphClient
from app.errors import InvalidRequestError
from app.graph import queries
from app.graph.mappers import records_to_dicts
from app.graph.ownership import company_identity
from app.schemas.responses import (
    AddressOccupant,
    ControlRoute,
    OwnershipCycle,
    SharedAddress,
    SharedControlResponse,
    SharedController,
)

DEFAULT_RESULT_LIMIT = 25


async def find_shared_controllers(
    client: GraphClient, company_a: str, company_b: str, limit: int = DEFAULT_RESULT_LIMIT
) -> SharedControlResponse:
    if company_a == company_b:
        raise InvalidRequestError("Choose two different companies to compare.")

    identity_a, identity_b, records = await asyncio.gather(
        company_identity(client, company_a),
        company_identity(client, company_b),
        client.read(
            queries.SHARED_CONTROLLERS,
            {"company_a": company_a, "company_b": company_b, "limit": limit},
        ),
    )

    controllers = [
        SharedController(
            id=row["id"],
            name=row["name"],
            is_pep=bool(row.get("isPEP")),
            closest_distance=row["closestDistance"],
            routes=[
                ControlRoute(
                    to_a=route["toA"],
                    to_b=route["toB"],
                    to_a_edges=route["toAEdges"],
                    to_b_edges=route["toBEdges"],
                )
                for route in row.get("routes") or []
            ],
        )
        for row in records_to_dicts(records)
    ]

    return SharedControlResponse(
        company_a=identity_a, company_b=identity_b, controllers=controllers
    )


async def find_shared_addresses(
    client: GraphClient, min_occupants: int = 2, limit: int = DEFAULT_RESULT_LIMIT
) -> list[SharedAddress]:
    records = await client.read(
        queries.SHARED_ADDRESSES, {"min_occupants": min_occupants, "limit": limit}
    )
    return [
        SharedAddress(
            address_id=row["addressId"],
            line=row.get("line"),
            city=row.get("city"),
            country_code=row.get("countryCode"),
            occupant_count=row["occupantCount"],
            occupants=[
                AddressOccupant(id=item["id"], name=item["name"])
                for item in row.get("occupants") or []
            ],
        )
        for row in records_to_dicts(records)
    ]


async def find_circular_ownership(
    client: GraphClient, limit: int = DEFAULT_RESULT_LIMIT
) -> list[OwnershipCycle]:
    records = await client.read(queries.CIRCULAR_OWNERSHIP, {"limit": limit})

    # A cycle of length n is matched once from each member, so the same loop
    # comes back n times with the start rotated. Deduplicate on the member set.
    seen: set[frozenset[str]] = set()
    cycles: list[OwnershipCycle] = []
    for row in records_to_dicts(records):
        signature = frozenset(row["memberIds"])
        if signature in seen:
            continue
        seen.add(signature)
        cycles.append(
            OwnershipCycle(
                hops=row["hops"],
                member_ids=row["memberIds"],
                member_names=row["memberNames"],
            )
        )
    return cycles
