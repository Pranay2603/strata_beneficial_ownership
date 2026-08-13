"""Risk assessment over an ownership structure.

The traversal happens in Cypher; the rules are applied here. That split is
deliberate. Aggregating sanctioned ownership correctly depends on a condition
about *where along a chain* a blocked party sits, and expressing that as a
predicate nested inside a path pattern produces Cypher that nobody can review
and nothing can unit test. :func:`aggregate_sanctioned_ownership` is a pure
function over plain data, so its edge cases can be tested without a database.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from app.db.driver import GraphClient
from app.graph import queries
from app.graph.entities import RiskFlags, fetch_risk_flags
from app.graph.mappers import records_to_dicts, round_percentage
from app.graph.ownership import PATH_LIMIT, company_identity
from app.schemas.responses import (
    ExposedParty,
    OwnershipCycle,
    RiskAssessment,
    RiskSignal,
    SecrecyHop,
)

# Jurisdictions at or above this secrecy score are worth surfacing on a chain.
SECRECY_SCORE_THRESHOLD = 70.0
CYCLE_LIMIT = 10


@dataclass
class OwnershipChain:
    """One bounded chain of OWNS relationships ending at the target company."""

    node_ids: list[str]
    node_names: list[str]
    node_types: list[str]
    effective_percentage: float

    @property
    def origin_id(self) -> str:
        return self.node_ids[0]

    @property
    def intermediate_ids(self) -> list[str]:
        return self.node_ids[1:-1]


@dataclass
class AggregatedParty:
    id: str
    name: str
    type: str
    percentage: float = 0.0
    shortest_chain: list[str] = field(default_factory=list)


def aggregate_sanctioned_ownership(
    chains: list[OwnershipChain], flags: dict[str, RiskFlags]
) -> tuple[float, list[AggregatedParty]]:
    """Aggregate the holdings of sanctioned parties under OFAC's 50% rule.

    The rule aggregates ownership held by blocked persons, directly or
    indirectly. The trap is double counting: if a blocked individual owns a
    blocked company which owns 60% of the target, the individual and the company
    each trace to 60%, and naively summing reports 120%.

    A chain is counted only when its origin is sanctioned *and* no intermediate
    node on it is sanctioned. That keeps exactly the sanctioned party nearest
    the target on every route — the frontier — so each slice of ownership is
    attributed once. A chain whose origin sits above another blocked party is
    dropped, because the party below it already accounts for that holding.
    """
    parties: dict[str, AggregatedParty] = {}

    for chain in chains:
        origin_flags = flags.get(chain.origin_id)
        if not origin_flags or not origin_flags.is_sanctioned:
            continue
        if any(
            (intermediate_flags := flags.get(node_id)) and intermediate_flags.is_sanctioned
            for node_id in chain.intermediate_ids
        ):
            continue

        party = parties.get(chain.origin_id)
        if party is None:
            party = AggregatedParty(
                id=chain.origin_id,
                name=chain.node_names[0],
                type=chain.node_types[0],
                shortest_chain=chain.node_names,
            )
            parties[chain.origin_id] = party
        elif len(chain.node_names) < len(party.shortest_chain):
            party.shortest_chain = chain.node_names

        party.percentage += chain.effective_percentage

    ranked = sorted(parties.values(), key=lambda p: p.percentage, reverse=True)
    total = min(sum(party.percentage for party in ranked), 100.0)
    return total, ranked


def aggregate_pep_ownership(
    chains: list[OwnershipChain], flags: dict[str, RiskFlags]
) -> list[AggregatedParty]:
    """Effective ownership held by politically exposed persons.

    No frontier rule here: a PEP is only ever a natural person, so a PEP can
    never sit above another PEP on an ownership chain and there is nothing to
    double count.
    """
    parties: dict[str, AggregatedParty] = {}
    for chain in chains:
        origin_flags = flags.get(chain.origin_id)
        if not origin_flags or not origin_flags.is_pep:
            continue
        party = parties.setdefault(
            chain.origin_id,
            AggregatedParty(
                id=chain.origin_id,
                name=chain.node_names[0],
                type=chain.node_types[0],
                shortest_chain=chain.node_names,
            ),
        )
        if len(chain.node_names) < len(party.shortest_chain):
            party.shortest_chain = chain.node_names
        party.percentage += chain.effective_percentage
    return sorted(parties.values(), key=lambda p: p.percentage, reverse=True)


async def assess_risk(
    client: GraphClient,
    company_id: str,
    max_depth: int,
    control_threshold: float,
) -> RiskAssessment:
    identity, path_records, cycle_records, secrecy_records = await asyncio.gather(
        company_identity(client, company_id),
        client.read(
            queries.OWNERSHIP_PATHS,
            {"company_id": company_id, "max_depth": max_depth, "path_limit": PATH_LIMIT},
        ),
        client.read(
            queries.CIRCULAR_OWNERSHIP_FOR_COMPANY,
            {"company_id": company_id, "limit": CYCLE_LIMIT},
        ),
        client.read(
            queries.SECRECY_ROUTING,
            {
                "company_id": company_id,
                "max_depth": max_depth,
                "min_secrecy_score": SECRECY_SCORE_THRESHOLD,
            },
        ),
    )

    chains = [
        OwnershipChain(
            node_ids=row["nodeIds"],
            node_names=row["nodeNames"],
            node_types=row["nodeTypes"],
            effective_percentage=row["effectivePercentage"],
        )
        for row in records_to_dicts(path_records)
    ]

    node_ids = {node_id for chain in chains for node_id in chain.node_ids}
    flags = await fetch_risk_flags(client, list(node_ids))

    sanctioned_total, sanctioned_parties = aggregate_sanctioned_ownership(chains, flags)
    pep_parties = aggregate_pep_ownership(chains, flags)

    cycles = [
        OwnershipCycle(
            hops=row["hops"], member_ids=row["memberIds"], member_names=row["memberNames"]
        )
        for row in records_to_dicts(cycle_records)
    ]
    secrecy_hops = [
        SecrecyHop(
            id=row["id"],
            name=row["name"],
            jurisdiction_code=row["jurisdictionCode"],
            jurisdiction_name=row["jurisdictionName"],
            secrecy_score=row["secrecyScore"],
        )
        for row in records_to_dicts(secrecy_records)
    ]

    is_blocked = sanctioned_total >= control_threshold

    return RiskAssessment(
        company_id=identity.id,
        company_name=identity.name,
        max_depth=max_depth,
        control_threshold=control_threshold,
        sanctioned_ownership_percentage=round_percentage(sanctioned_total),
        is_blocked=is_blocked,
        sanctioned_contributors=[_to_exposed(p, flags) for p in sanctioned_parties],
        pep_owners=[_to_exposed(p, flags) for p in pep_parties],
        cycles=cycles,
        secrecy_hops=secrecy_hops,
        signals=_build_signals(
            sanctioned_total, control_threshold, is_blocked,
            sanctioned_parties, pep_parties, cycles, secrecy_hops,
        ),
    )


def _to_exposed(party: AggregatedParty, flags: dict[str, RiskFlags]) -> ExposedParty:
    entity_flags = flags.get(party.id, RiskFlags())
    return ExposedParty(
        id=party.id,
        name=party.name,
        type=party.type,
        effective_percentage=round_percentage(min(party.percentage, 100.0)),
        is_pep=entity_flags.is_pep,
        sanctions=entity_flags.sanctions,
        shortest_chain=party.shortest_chain,
    )


def _build_signals(
    sanctioned_total: float,
    control_threshold: float,
    is_blocked: bool,
    sanctioned_parties: list[AggregatedParty],
    pep_parties: list[AggregatedParty],
    cycles: list[OwnershipCycle],
    secrecy_hops: list[SecrecyHop],
) -> list[RiskSignal]:
    signals: list[RiskSignal] = []

    if is_blocked:
        signals.append(
            RiskSignal(
                code="ofac_fifty_percent_rule",
                severity="high",
                title=f"Blocked under the {control_threshold:g}% rule",
                detail=(
                    f"Sanctioned parties hold {sanctioned_total:.1f}% of this company "
                    f"in aggregate, at or above the {control_threshold:g}% threshold. "
                    "The entity is treated as blocked even though it is not itself listed."
                ),
            )
        )
    elif sanctioned_parties:
        signals.append(
            RiskSignal(
                code="sanctions_exposure_below_threshold",
                severity="medium",
                title="Sanctions exposure below the control threshold",
                detail=(
                    f"Sanctioned parties hold {sanctioned_total:.1f}% in aggregate, under "
                    f"the {control_threshold:g}% threshold. Not blocked, but the exposure "
                    "is reportable and a small structural change could cross the line."
                ),
            )
        )

    if pep_parties:
        leader = pep_parties[0]
        signals.append(
            RiskSignal(
                code="pep_ownership",
                severity="medium",
                title="Politically exposed person in the ownership chain",
                detail=(
                    f"{leader.name} is a politically exposed person holding "
                    f"{leader.percentage:.1f}% effective ownership."
                    + (
                        f" {len(pep_parties) - 1} further PEP holder(s) identified."
                        if len(pep_parties) > 1
                        else ""
                    )
                ),
            )
        )

    if cycles:
        signals.append(
            RiskSignal(
                code="circular_ownership",
                severity="high",
                title="Circular shareholding detected",
                detail=(
                    f"This company ultimately owns itself through a chain of "
                    f"{cycles[0].hops} holdings: "
                    # The member list is the open chain; closing it back to the
                    # origin is what makes it read as a loop.
                    f"{' → '.join([*cycles[0].member_names, cycles[0].member_names[0]])}. "
                    "Circular structures obscure ultimate control and inflate naive "
                    "ownership calculations."
                ),
            )
        )

    if secrecy_hops:
        names = ", ".join(sorted({hop.jurisdiction_name for hop in secrecy_hops}))
        signals.append(
            RiskSignal(
                code="secrecy_jurisdiction_routing",
                severity="medium",
                title="Ownership routed through high-secrecy jurisdictions",
                detail=(
                    f"{len(secrecy_hops)} "
                    + (
                        "entity on the ownership chain is"
                        if len(secrecy_hops) == 1
                        else "entities on the ownership chain are"
                    )
                    + f" incorporated in: {names}."
                ),
            )
        )

    if not signals:
        signals.append(
            RiskSignal(
                code="no_signals",
                severity="info",
                title="No risk signals raised",
                detail=(
                    "No sanctioned or politically exposed parties, circular holdings, or "
                    "high-secrecy jurisdictions were found on the ownership chains within "
                    "the configured traversal depth."
                ),
            )
        )

    return signals
