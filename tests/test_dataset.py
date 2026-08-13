"""Integrity of the seed data.

A broken dataset shows up as a missing edge in the UI hours later. These checks
fail at build time instead.
"""

from __future__ import annotations

from collections import defaultdict

from app.scenarios import SCENARIOS
from scripts.dataset import build_dataset
from tests.conftest import effective_ownership_by_person, enumerate_chains, find_cycles


def test_every_reference_resolves(full_dataset):
    entity_ids = {item["id"] for item in full_dataset.companies}
    entity_ids |= {item["id"] for item in full_dataset.people}
    company_ids = {item["id"] for item in full_dataset.companies}
    address_ids = {item["id"] for item in full_dataset.addresses}
    program_ids = {item["id"] for item in full_dataset.programs}
    jurisdiction_codes = {item["code"] for item in full_dataset.jurisdictions}

    for row in full_dataset.ownership:
        assert row["ownerId"] in entity_ids, row
        assert row["companyId"] in company_ids, row
    for row in full_dataset.officerships:
        assert row["personId"] in entity_ids, row
        assert row["companyId"] in company_ids, row
    for row in full_dataset.sanctions:
        assert row["entityId"] in entity_ids, row
        assert row["programId"] in program_ids, row
    for row in full_dataset.registrations:
        assert row["entityId"] in company_ids, row
        assert row["addressId"] in address_ids, row
    for company in full_dataset.companies:
        assert company["jurisdiction"] in jurisdiction_codes, company


def test_no_company_is_more_than_fully_owned(full_dataset):
    totals: dict[str, float] = defaultdict(float)
    for row in full_dataset.ownership:
        totals[row["companyId"]] += row["percentage"]
    over = {cid: round(t, 2) for cid, t in totals.items() if t > 100.01}
    assert not over, f"companies owned more than 100%: {over}"


def test_ids_are_unique(full_dataset):
    for label, rows, key in [
        ("companies", full_dataset.companies, "id"),
        ("people", full_dataset.people, "id"),
        ("addresses", full_dataset.addresses, "id"),
        ("programs", full_dataset.programs, "id"),
        ("jurisdictions", full_dataset.jurisdictions, "code"),
    ]:
        seen = [row[key] for row in rows]
        assert len(seen) == len(set(seen)), f"duplicate {label} {key}"


def test_dataset_reaches_the_intended_scale(full_dataset):
    """The free tier is sized for a few thousand nodes; aim for that."""
    nodes = len(full_dataset.companies) + len(full_dataset.people) + len(full_dataset.addresses)
    relationships = (
        len(full_dataset.ownership)
        + len(full_dataset.officerships)
        + len(full_dataset.sanctions)
        + len(full_dataset.registrations)
    )
    assert nodes > 1_500, nodes
    assert relationships > 3_000, relationships


def test_generation_is_deterministic():
    first, second = build_dataset(background_groups=20), build_dataset(background_groups=20)
    assert first.companies == second.companies
    assert first.ownership == second.ownership


def test_every_scenario_points_at_a_real_company(full_dataset):
    company_ids = {item["id"] for item in full_dataset.companies}
    for scenario in SCENARIOS:
        assert scenario.company_id in company_ids, scenario


def test_diamond_reconverges_on_a_single_owner(dataset):
    """Meridian: four distinct chains, none over 33%, summing to 100%."""
    chains = enumerate_chains(dataset, "c-meridian-logistics")
    vance = [c for c in chains if c.origin_id == "p-eleanor-vance"]

    assert len(vance) == 4
    assert max(c.effective_percentage for c in vance) < 34.0

    totals = effective_ownership_by_person(dataset, "c-meridian-logistics")
    assert round(totals["p-eleanor-vance"], 2) == 100.0


def test_circular_ownership_is_detected(dataset):
    """Orpheus owns Eurydice owns Lyra owns Orpheus."""
    cycles = find_cycles(dataset)
    members = {frozenset(cycle) for cycle in cycles}
    assert (
        frozenset({"c-orpheus-trading", "c-eurydice-invest", "c-lyra-capital"}) in members
    ), cycles


def test_traversal_never_revisits_a_node(dataset):
    """CognoDB enforces node uniqueness in variable-length paths.

    This is the difference that makes `(c)-[:OWNS*2..6]->(c)` match nothing on
    CognoDB while working on Neo4j, and it is why cycles are found by matching
    an open chain and closing it with a separate hop. No chain the application
    reasons about may contain a repeated node.
    """
    for chain in enumerate_chains(dataset, "c-orpheus-trading"):
        assert len(set(chain.node_ids)) == len(chain.node_ids), chain.node_ids


def test_opaque_structure_is_mostly_unattributable(dataset):
    """Vantage Point: only Palma's 30% traces to a natural person."""
    totals = effective_ownership_by_person(dataset, "c-vantage-point")
    assert round(sum(totals.values()), 2) == 30.0
    assert list(totals) == ["p-carlos-medina"]


def test_all_data_is_flagged_as_fictional(full_dataset):
    """Sanctions references must never look like real listings."""
    for row in full_dataset.sanctions:
        assert "FICTIONAL" in row["programRef"], row
