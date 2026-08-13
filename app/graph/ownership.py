"""Beneficial ownership resolution and the graph view that explains it."""

from __future__ import annotations

import asyncio

from app.db.driver import GraphClient
from app.errors import NotFoundError
from app.graph import queries
from app.graph.entities import fetch_risk_flags
from app.graph.mappers import records_to_dicts, round_percentage
from app.schemas.responses import (
    BeneficialOwner,
    BeneficialOwnershipResponse,
    ContributingPath,
    EntitySummary,
    GraphEdge,
    GraphNode,
    GraphView,
)

# How many individual chains to return per owner. The total is the number that
# matters; the chains are evidence, and three or four make the point without
# turning the response into a dump.
MAX_PATHS_PER_OWNER = 5

# Ceilings on how much structure a single request will pull back. A pathological
# structure should degrade to a truncated view, not exhaust a 256 MB instance.
PATH_LIMIT = 500
EDGE_LIMIT = 300


async def company_identity(client: GraphClient, company_id: str) -> EntitySummary:
    records = await client.read(queries.COMPANY_IDENTITY, {"company_id": company_id})
    rows = records_to_dicts(records)
    if not rows:
        raise NotFoundError(f"No company found with id {company_id!r}.")
    return EntitySummary.model_validate(rows[0])


async def resolve_beneficial_owners(
    client: GraphClient,
    company_id: str,
    threshold: float,
    max_depth: int,
) -> BeneficialOwnershipResponse:
    identity, records = await asyncio.gather(
        company_identity(client, company_id),
        client.read(
            queries.EFFECTIVE_OWNERSHIP,
            {
                "company_id": company_id,
                "max_depth": max_depth,
                "max_paths_per_owner": MAX_PATHS_PER_OWNER,
            },
        ),
    )

    rows = records_to_dicts(records)
    flags = await fetch_risk_flags(client, [row["id"] for row in rows])

    all_owners: list[BeneficialOwner] = []
    for row in rows:
        entity_flags = flags.get(row["id"])
        all_owners.append(
            BeneficialOwner(
                id=row["id"],
                name=row["name"],
                nationality=row.get("nationality"),
                is_pep=bool(row.get("isPEP")),
                effective_percentage=round_percentage(row["effectivePercentage"]),
                path_count=row["pathCount"],
                is_sanctioned=bool(entity_flags and entity_flags.is_sanctioned),
                sanctions=entity_flags.sanctions if entity_flags else [],
                contributing_paths=[
                    ContributingPath(
                        percentage=round_percentage(path["percentage"]),
                        hop_ids=path["hops"],
                        hop_names=path["hopNames"],
                        edge_percentages=path["edges"],
                    )
                    for path in row.get("contributingPaths") or []
                ],
            )
        )

    # Circular shareholding can push the naive sum above 100. Relationship
    # uniqueness stops the traversal looping forever, but a share routed through
    # a cycle is still counted on each distinct chain, so the total is clamped
    # and the cycle itself is reported separately as a risk signal.
    attributed = min(sum(owner.effective_percentage for owner in all_owners), 100.0)
    above_threshold = [o for o in all_owners if o.effective_percentage >= threshold]

    return BeneficialOwnershipResponse(
        company_id=identity.id,
        company_name=identity.name,
        threshold=threshold,
        max_depth=max_depth,
        owners=above_threshold,
        attributed_percentage=round_percentage(attributed),
        unattributed_percentage=round_percentage(100.0 - attributed),
        below_threshold_count=len(all_owners) - len(above_threshold),
    )


async def build_graph_view(
    client: GraphClient, company_id: str, max_depth: int
) -> GraphView:
    identity, records = await asyncio.gather(
        company_identity(client, company_id),
        client.read(
            queries.OWNERSHIP_SUBGRAPH,
            {"company_id": company_id, "max_depth": max_depth, "edge_limit": EDGE_LIMIT},
        ),
    )

    rows = records_to_dicts(records)
    nodes: dict[str, GraphNode] = {}
    edges: list[GraphEdge] = []

    for row in rows:
        for prefix in ("source", "target"):
            node_id = row[f"{prefix}Id"]
            if node_id not in nodes:
                nodes[node_id] = GraphNode(
                    id=node_id,
                    name=row[f"{prefix}Name"],
                    type=row[f"{prefix}Type"],
                    jurisdiction=row.get(f"{prefix}Jurisdiction"),
                    is_root=node_id == company_id,
                )
        edges.append(
            GraphEdge(
                id=f"{row['sourceId']}->{row['targetId']}",
                source=row["sourceId"],
                target=row["targetId"],
                percentage=round_percentage(row["percentage"]),
            )
        )

    # The root always appears, even when nothing owns it — an isolated company
    # should render as a single node rather than an empty canvas.
    if company_id not in nodes:
        nodes[company_id] = GraphNode(
            id=identity.id,
            name=identity.name,
            type="Company",
            jurisdiction=identity.jurisdiction,
            is_root=True,
        )

    flags = await fetch_risk_flags(client, list(nodes))
    for node_id, node in nodes.items():
        entity_flags = flags.get(node_id)
        if entity_flags:
            node.is_sanctioned = entity_flags.is_sanctioned
            node.is_pep = entity_flags.is_pep

    return GraphView(
        root_id=company_id,
        max_depth=max_depth,
        nodes=list(nodes.values()),
        edges=edges,
        truncated=len(rows) >= EDGE_LIMIT,
    )
