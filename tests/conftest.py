"""Shared fixtures and a pure-Python reference traversal.

The reference traversal exists so the ownership arithmetic and the sanctions
rule can be tested against the real seed data without a database. It enumerates
the same bounded, relationship-unique paths the Cypher does, which means a test
failure points at the logic or the dataset rather than at connectivity.
"""

from __future__ import annotations

from collections import defaultdict

import pytest

from app.graph.entities import RiskFlags
from app.graph.risk import OwnershipChain
from app.schemas.responses import Sanction
from scripts.dataset import Dataset, build_dataset

TRAVERSAL_CEILING = 6


@pytest.fixture(scope="session")
def dataset() -> Dataset:
    # No background population: the curated scenarios are what the assertions
    # are about, and generating 240 groups for every session is wasted time.
    return build_dataset(background_groups=0)


@pytest.fixture(scope="session")
def full_dataset() -> Dataset:
    return build_dataset()


@pytest.fixture(scope="session")
def flags(dataset: Dataset) -> dict[str, RiskFlags]:
    sanctions_by_entity: dict[str, list[Sanction]] = defaultdict(list)
    for row in dataset.sanctions:
        sanctions_by_entity[row["entityId"]].append(
            Sanction(
                program_id=row["programId"],
                listed_on=row["listedOn"],
                reference=row["programRef"],
            )
        )

    result: dict[str, RiskFlags] = {}
    for company in dataset.companies:
        result[company["id"]] = RiskFlags(
            is_pep=False, sanctions=sanctions_by_entity.get(company["id"], [])
        )
    for person in dataset.people:
        result[person["id"]] = RiskFlags(
            is_pep=bool(person["isPEP"]),
            sanctions=sanctions_by_entity.get(person["id"], []),
        )
    return result


def enumerate_chains(
    dataset: Dataset, company_id: str, max_depth: int = TRAVERSAL_CEILING
) -> list[OwnershipChain]:
    """Every bounded ownership chain ending at `company_id`.

    Mirrors `MATCH path = (owner)-[:OWNS*1..6]->(target)` as CognoDB evaluates
    it. CognoDB enforces **node** uniqueness within a variable-length path — a
    traversal never returns to a node already on the path — where Neo4j enforces
    only relationship uniqueness and so permits a node to repeat. The stricter
    rule is modelled here so these tests predict the engine the application
    actually runs against.
    """
    owners_of: dict[str, list[dict]] = defaultdict(list)
    for row in dataset.ownership:
        owners_of[row["companyId"]].append(row)

    names = {item["id"]: item["name"] for item in dataset.companies}
    names.update({item["id"]: item["name"] for item in dataset.people})
    types = {item["id"]: "Company" for item in dataset.companies}
    types.update({item["id"]: "Person" for item in dataset.people})

    chains: list[OwnershipChain] = []

    def walk(node_id: str, trail: list[str], visited: frozenset[str], share: float) -> None:
        if len(trail) - 1 >= max_depth:
            return
        for edge in owners_of.get(node_id, []):
            owner_id = edge["ownerId"]
            if owner_id in visited:
                continue
            next_share = share * edge["percentage"] / 100.0
            node_ids = [owner_id, *trail]
            chains.append(
                OwnershipChain(
                    node_ids=node_ids,
                    node_names=[names[n] for n in node_ids],
                    node_types=[types[n] for n in node_ids],
                    effective_percentage=next_share * 100.0,
                )
            )
            walk(owner_id, node_ids, visited | {owner_id}, next_share)

    walk(company_id, [company_id], frozenset({company_id}), 1.0)
    return chains


def find_cycles(dataset: Dataset, max_depth: int = TRAVERSAL_CEILING) -> list[list[str]]:
    """Companies that ultimately own themselves.

    Mirrors the two-part Cypher: an open chain of distinct nodes, closed by a
    single edge back to the origin. Returns the member ids of each distinct
    cycle, deduplicated across rotations.
    """
    owns: dict[str, list[str]] = defaultdict(list)
    for row in dataset.ownership:
        owns[row["ownerId"]].append(row["companyId"])

    company_ids = {item["id"] for item in dataset.companies}
    found: dict[frozenset[str], list[str]] = {}

    def walk(origin: str, node: str, trail: list[str], visited: frozenset[str]) -> None:
        for nxt in owns.get(node, []):
            if nxt == origin and len(trail) >= 2:
                found.setdefault(frozenset(trail), list(trail))
                continue
            if nxt in visited or nxt not in company_ids or len(trail) >= max_depth - 1:
                continue
            walk(origin, nxt, [*trail, nxt], visited | {nxt})

    for company_id in sorted(company_ids):
        walk(company_id, company_id, [company_id], frozenset({company_id}))
    return list(found.values())


def effective_ownership_by_person(
    dataset: Dataset, company_id: str, max_depth: int = TRAVERSAL_CEILING
) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    person_ids = {item["id"] for item in dataset.people}
    for chain in enumerate_chains(dataset, company_id, max_depth):
        if chain.origin_id in person_ids:
            totals[chain.origin_id] += chain.effective_percentage
    return dict(totals)
