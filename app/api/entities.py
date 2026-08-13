"""Entity search, person profiles and dataset statistics."""

from __future__ import annotations

from fastapi import APIRouter, Path, Query

from app.api.deps import ClientDep
from app.graph import entities
from app.scenarios import SCENARIOS, Scenario
from app.schemas.responses import DatasetStats, PersonProfile, SearchResponse

router = APIRouter(tags=["entities"])


@router.get("/scenarios", response_model=list[Scenario])
async def scenarios() -> list[Scenario]:
    """Curated starting points for the landing page.

    Static metadata — no database call, so the landing page still renders its
    guidance when the database is unreachable.
    """
    return SCENARIOS


@router.get("/search", response_model=SearchResponse)
async def search(
    client: ClientDep,
    q: str = Query(..., min_length=2, max_length=120, description="Name fragment to match."),
    limit: int = Query(20, ge=1, le=50),
) -> SearchResponse:
    """Find companies and people by name fragment."""
    results = await entities.search_entities(client, q, limit)
    return SearchResponse(query=q, count=len(results), results=results)


@router.get("/people/{person_id}", response_model=PersonProfile)
async def person(client: ClientDep, person_id: str = Path(..., min_length=1)) -> PersonProfile:
    return await entities.get_person_profile(client, person_id)


@router.get("/stats", response_model=DatasetStats)
async def stats(client: ClientDep) -> DatasetStats:
    """Counts for the loaded dataset, used by the landing page."""
    return await entities.get_dataset_stats(client)
