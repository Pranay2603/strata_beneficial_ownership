"""The OFAC 50% aggregation rule.

The trap this guards against is double counting. When one blocked party sits
above another on the same chain, both trace to the same slice of ownership, and
summing them reports a figure that can exceed 100%.
"""

from __future__ import annotations

from app.graph.entities import RiskFlags
from app.graph.risk import aggregate_pep_ownership, aggregate_sanctioned_ownership
from app.schemas.responses import Sanction
from tests.conftest import enumerate_chains

CONTROL_THRESHOLD = 50.0


def _sanctioned() -> RiskFlags:
    return RiskFlags(sanctions=[Sanction(program="Test programme")])


def _clean() -> RiskFlags:
    return RiskFlags()


def test_stacked_blocked_parties_are_not_double_counted(dataset, flags):
    """Halcyon Freight: the scenario the frontier rule exists for.

    Dmitri Arsov is sanctioned and wholly owns Tiberius, which is separately
    sanctioned. Tiberius holds 45% of Halcyon directly; Arsov also holds 60% of
    unsanctioned Selene, which holds 35%.

    Counting every sanctioned party on every chain gives 45 + 45 + 21 = 111%.
    Counting only the blocked party nearest the target on each chain gives
    45 + 21 = 66%.
    """
    chains = enumerate_chains(dataset, "c-halcyon-freight")
    total, parties = aggregate_sanctioned_ownership(chains, flags)

    assert total == 66.0
    assert total >= CONTROL_THRESHOLD, "Halcyon must be blocked"

    by_id = {party.id: party for party in parties}
    assert set(by_id) == {"c-tiberius-holdings", "p-dmitri-arsov"}
    assert by_id["c-tiberius-holdings"].percentage == 45.0
    # 60% of Selene's 35% — Arsov's holding through the unsanctioned route only.
    assert round(by_id["p-dmitri-arsov"].percentage, 2) == 21.0


def test_naive_summation_would_overstate(dataset, flags):
    """Guards the claim the frontier rule makes: without it the total is wrong."""
    chains = enumerate_chains(dataset, "c-halcyon-freight")
    naive = sum(
        chain.effective_percentage
        for chain in chains
        if flags[chain.origin_id].is_sanctioned
    )
    assert round(naive, 2) == 111.0
    assert naive > 100.0


def test_exposure_just_below_threshold_is_not_blocked(dataset, flags):
    """Kestrel Marine: 79% of 62% is 48.98%, fractionally under the line."""
    chains = enumerate_chains(dataset, "c-kestrel-marine")
    total, parties = aggregate_sanctioned_ownership(chains, flags)

    assert round(total, 2) == 48.98
    assert total < CONTROL_THRESHOLD
    assert [party.id for party in parties] == ["p-ivan-petrov"]


def test_clean_structure_has_no_exposure(dataset, flags):
    chains = enumerate_chains(dataset, "c-northwind-renewables")
    total, parties = aggregate_sanctioned_ownership(chains, flags)
    assert total == 0.0
    assert parties == []


def test_direct_holding_by_blocked_party():
    chains = enumerate_chains_from_edges([("s", "target", 55.0)])
    flags = {"s": _sanctioned(), "target": _clean()}
    total, parties = aggregate_sanctioned_ownership(chains, flags)
    assert total == 55.0
    assert parties[0].id == "s"


def test_blocked_party_above_blocked_party_yields_the_lower_one_only():
    # top -> middle -> target, both top and middle blocked.
    chains = enumerate_chains_from_edges(
        [("middle", "target", 40.0), ("top", "middle", 100.0)], stack=True
    )
    flags = {"top": _sanctioned(), "middle": _sanctioned(), "target": _clean()}
    total, parties = aggregate_sanctioned_ownership(chains, flags)

    assert total == 40.0
    assert [party.id for party in parties] == ["middle"]


def test_aggregate_is_capped_at_one_hundred():
    chains = enumerate_chains_from_edges(
        [("a", "target", 80.0), ("b", "target", 80.0)]
    )
    flags = {"a": _sanctioned(), "b": _sanctioned(), "target": _clean()}
    total, _ = aggregate_sanctioned_ownership(chains, flags)
    assert total == 100.0


def test_pep_ownership_sums_across_chains(dataset, flags):
    """Vasile Antonescu holds Aurelia directly (35%) and via Danube (65% x 40%)."""
    chains = enumerate_chains(dataset, "c-aurelia-power")
    parties = aggregate_pep_ownership(chains, flags)

    assert [party.id for party in parties] == ["p-vasile-antonescu"]
    assert round(parties[0].percentage, 2) == 61.0


# -- helpers ---------------------------------------------------------------


def enumerate_chains_from_edges(edges, stack: bool = False):
    """Build chains directly, for cases with no counterpart in the seed data."""
    from app.graph.risk import OwnershipChain

    if not stack:
        return [
            OwnershipChain(
                node_ids=[owner, target],
                node_names=[owner, target],
                node_types=["Company", "Company"],
                effective_percentage=pct,
            )
            for owner, target, pct in edges
        ]

    (mid, target, mid_pct), (top, _, top_pct) = edges
    return [
        OwnershipChain([mid, target], [mid, target], ["Company"] * 2, mid_pct),
        OwnershipChain(
            [top, mid, target], [top, mid, target], ["Company"] * 3, mid_pct * top_pct / 100.0
        ),
    ]
