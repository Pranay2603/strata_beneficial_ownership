"""Curated entry points for the landing page.

A reviewer opening the hosted link has no company in mind and no ids to type.
Each entry names a structure in the seed data and says what it demonstrates, so
the first click lands on something that makes the point rather than on an empty
search box.

These ids are the contract with the seed data; `tests/test_dataset.py` asserts
every one of them resolves to a real company.
"""

from __future__ import annotations

from pydantic import BaseModel


class Scenario(BaseModel):
    company_id: str
    title: str
    subtitle: str
    detail: str
    #: Drives the accent colour on the card: high | medium | clear | info.
    tone: str


SCENARIOS: list[Scenario] = [
    Scenario(
        company_id="c-halcyon-freight",
        title="Halcyon Freight Ltd",
        subtitle="Blocked under the 50% rule",
        detail=(
            "Two sanctioned parties, one stacked above the other. Counting both on "
            "every chain reports 111%; the correct aggregate is 66%."
        ),
        tone="high",
    ),
    Scenario(
        company_id="c-kestrel-marine",
        title="Kestrel Marine Services Ltd",
        subtitle="48.98% — just under the line",
        detail=(
            "Sanctions exposure two hops up that lands fractionally below the "
            "control threshold. Not blocked, but reportable."
        ),
        tone="medium",
    ),
    Scenario(
        company_id="c-meridian-logistics",
        title="Meridian Logistics Group plc",
        subtitle="One owner, four chains",
        detail=(
            "No single chain exceeds 33%. Only summing across all four reveals "
            "that one person holds 100%."
        ),
        tone="info",
    ),
    Scenario(
        company_id="c-orpheus-trading",
        title="Orpheus Trading Sarl",
        subtitle="Circular shareholding",
        detail="Three companies that ultimately own themselves.",
        tone="high",
    ),
    Scenario(
        company_id="c-vantage-point",
        title="Vantage Point Capital Ltd",
        subtitle="70% unattributable",
        detail=(
            "Ownership dead-ends in nominee companies across four secrecy "
            "jurisdictions."
        ),
        tone="medium",
    ),
    Scenario(
        company_id="c-bramble-co",
        title="Bramble & Co Ltd",
        subtitle="Shared control",
        detail=(
            "Compare with Thistle Retail Group: one person controls both, by "
            "ownership on one side and a directorship on the other."
        ),
        tone="info",
    ),
    Scenario(
        company_id="c-northwind-renewables",
        title="Northwind Renewables GmbH",
        subtitle="Clean structure",
        detail="Two named owners, one jurisdiction, no signals raised.",
        tone="clear",
    ),
]
