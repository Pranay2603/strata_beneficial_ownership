"""The query catalogue.

Exposes the actual Cypher the application runs, read from `app.graph.queries`
rather than copied. The UI renders this so a reader can see the statement behind
a result, and because it is the same constant the request executed, the two
cannot drift apart.
"""

from __future__ import annotations

from textwrap import dedent

from fastapi import APIRouter
from pydantic import BaseModel

from app.graph import queries

router = APIRouter(tags=["meta"])


class CatalogueEntry(BaseModel):
    key: str
    name: str
    purpose: str
    #: Why this is awkward to express relationally, where that is the point.
    versus_sql: str | None
    cypher: str


_ENTRIES: list[tuple[str, str, str, str | None, str]] = [
    (
        "effective_ownership",
        "Effective beneficial ownership",
        "Multiplies the percentages along each ownership chain, then sums across every "
        "distinct chain that reaches the same person.",
        "A recursive CTE can walk the hierarchy, but carrying a running product down each "
        "branch, re-aggregating where branches reconverge, and still returning the "
        "individual chains as evidence turns into hundreds of lines.",
        queries.EFFECTIVE_OWNERSHIP,
    ),
    (
        "ownership_paths",
        "Ownership chains",
        "Every bounded chain of holdings reaching the company, from any holder type. Feeds "
        "the sanctions aggregation and the evidence shown beneath each owner.",
        None,
        queries.OWNERSHIP_PATHS,
    ),
    (
        "circular_ownership",
        "Circular shareholding",
        "Companies that ultimately own themselves.",
        "One line here. In SQL it is a cycle-guarded recursive CTE carrying a visited-set "
        "array to avoid looping forever.",
        queries.CIRCULAR_OWNERSHIP,
    ),
    (
        "shared_controllers",
        "Shared control between two companies",
        "People who control both companies, through ownership or officership, at any depth "
        "up to four hops.",
        "OWNS and OFFICER_OF are separate tables relationally, so 'any control path of up to "
        "four hops' becomes a UNION over every combination of hop count and edge type at "
        "each position. Here it is one pattern.",
        queries.SHARED_CONTROLLERS,
    ),
    (
        "secrecy_routing",
        "Routing through secrecy jurisdictions",
        "Entities on the ownership chain incorporated in high-secrecy jurisdictions.",
        None,
        queries.SECRECY_ROUTING,
    ),
    (
        "shared_addresses",
        "Shared registered offices",
        "Addresses serving as the registered office for several companies — a different "
        "traversal shape, two hops through a shared node rather than a descent.",
        None,
        queries.SHARED_ADDRESSES,
    ),
    (
        "risk_flags",
        "Sanction and PEP status",
        "Batched lookup decorating a traversal result, split by label so the per-label "
        "uniqueness constraints can be used.",
        None,
        queries.RISK_FLAGS_FOR_ENTITIES,
    ),
]

CATALOGUE: list[CatalogueEntry] = [
    CatalogueEntry(
        key=key,
        name=name,
        purpose=purpose,
        versus_sql=versus_sql,
        cypher=dedent(cypher).strip(),
    )
    for key, name, purpose, versus_sql, cypher in _ENTRIES
]


@router.get("/queries", response_model=list[CatalogueEntry])
async def query_catalogue() -> list[CatalogueEntry]:
    """The Cypher this application runs, as it is written in the source."""
    return CATALOGUE
