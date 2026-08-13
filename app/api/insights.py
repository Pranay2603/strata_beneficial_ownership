"""Portfolio-wide patterns and cross-company comparison."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import ClientDep
from app.graph import analysis
from app.schemas.responses import OwnershipCycle, SharedAddress, SharedControlResponse

router = APIRouter(tags=["insights"])


@router.get("/control/shared", response_model=SharedControlResponse)
async def shared_control(
    client: ClientDep,
    a: str = Query(..., min_length=1, description="First company id."),
    b: str = Query(..., min_length=1, description="Second company id."),
    limit: int = Query(25, ge=1, le=50),
) -> SharedControlResponse:
    """People who control both companies, by ownership or officership.

    Traverses OWNS and OFFICER_OF interchangeably. In a relational schema those
    are separate tables, so "any control path of up to four hops" becomes a
    union over every combination of hop count and edge type.
    """
    return await analysis.find_shared_controllers(client, a, b, limit)


@router.get("/insights/cycles", response_model=list[OwnershipCycle])
async def circular_ownership(
    client: ClientDep, limit: int = Query(25, ge=1, le=50)
) -> list[OwnershipCycle]:
    """Companies that ultimately own themselves."""
    return await analysis.find_circular_ownership(client, limit)


@router.get("/insights/shared-addresses", response_model=list[SharedAddress])
async def shared_addresses(
    client: ClientDep,
    min_occupants: int = Query(2, ge=2, le=50),
    limit: int = Query(25, ge=1, le=50),
) -> list[SharedAddress]:
    """Addresses serving as the registered office for several companies."""
    return await analysis.find_shared_addresses(client, min_occupants, limit)
