"""Company profile, beneficial ownership, risk assessment and graph view."""

from __future__ import annotations

from fastapi import APIRouter, Path, Query

from app.api.deps import ClientDep, SettingsDep
from app.graph import entities, ownership, risk
from app.graph.queries import clamp_depth
from app.schemas.responses import (
    BeneficialOwnershipResponse,
    CompanyProfile,
    GraphView,
    RiskAssessment,
)

router = APIRouter(prefix="/companies", tags=["companies"])

CompanyId = Path(..., min_length=1, description="Company identifier, e.g. 'c-northwind-holdings'.")
DepthQuery = Query(
    None,
    ge=1,
    le=10,
    description="Maximum ownership hops to traverse. Clamped to the configured ceiling.",
)


@router.get("/{company_id}", response_model=CompanyProfile)
async def company_profile(client: ClientDep, company_id: str = CompanyId) -> CompanyProfile:
    return await entities.get_company_profile(client, company_id)


@router.get("/{company_id}/beneficial-owners", response_model=BeneficialOwnershipResponse)
async def beneficial_owners(
    client: ClientDep,
    settings: SettingsDep,
    company_id: str = CompanyId,
    threshold: float | None = Query(
        None,
        ge=0,
        le=100,
        description="Minimum effective ownership to report. Defaults to the 25% statutory threshold.",
    ),
    max_depth: int | None = DepthQuery,
) -> BeneficialOwnershipResponse:
    """Resolve the natural persons who ultimately own this company.

    Effective ownership is the product of the percentages along each chain,
    summed across every distinct chain reaching the same person.
    """
    return await ownership.resolve_beneficial_owners(
        client,
        company_id,
        threshold=settings.default_ubo_threshold if threshold is None else threshold,
        max_depth=clamp_depth(max_depth, settings.max_traversal_depth),
    )


@router.get("/{company_id}/risk", response_model=RiskAssessment)
async def company_risk(
    client: ClientDep,
    settings: SettingsDep,
    company_id: str = CompanyId,
    max_depth: int | None = DepthQuery,
) -> RiskAssessment:
    """Sanctions exposure, PEP involvement, circular holdings and opacity."""
    return await risk.assess_risk(
        client,
        company_id,
        max_depth=clamp_depth(max_depth, settings.max_traversal_depth),
        control_threshold=settings.sanctions_control_threshold,
    )


@router.get("/{company_id}/graph", response_model=GraphView)
async def company_graph(
    client: ClientDep,
    settings: SettingsDep,
    company_id: str = CompanyId,
    max_depth: int | None = DepthQuery,
) -> GraphView:
    """The ownership cascade above this company, as nodes and edges."""
    return await ownership.build_graph_view(
        client, company_id, max_depth=clamp_depth(max_depth, settings.max_traversal_depth)
    )
