"""Response models.

These are the contract between the API and the frontend. Declaring them
explicitly (rather than returning bare dicts) means FastAPI generates accurate
OpenAPI documentation, and a field renamed in the graph layer breaks here
rather than silently in the browser.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Sanction(BaseModel):
    """A sanctions listing.

    Field names are snake_case like every other model here. Cypher returns
    camelCase keys, so the mapping happens explicitly in `app.graph.entities`
    rather than through aliases — FastAPI serialises aliases by default, and a
    single aliased model would emit camelCase into an otherwise snake_case API.
    """

    program_id: str | None = None
    program: str | None = None
    authority: str | None = None
    listed_on: str | None = None
    reference: str | None = None


class EntitySummary(BaseModel):
    id: str
    name: str
    type: str
    jurisdiction: str | None = None
    status: str | None = None


class SearchResponse(BaseModel):
    query: str
    count: int
    results: list[EntitySummary]


class DirectOwner(BaseModel):
    id: str
    name: str
    type: str
    percentage: float
    since: str | None = None
    source: str | None = None


class Officer(BaseModel):
    id: str
    name: str
    role: str
    appointed_on: str | None = None
    is_pep: bool = False


class Holding(BaseModel):
    id: str
    name: str
    jurisdiction: str | None = None
    percentage: float


class Address(BaseModel):
    id: str | None = None
    line: str | None = None
    city: str | None = None
    country_code: str | None = None


class CompanyProfile(BaseModel):
    id: str
    name: str
    jurisdiction_code: str | None = None
    jurisdiction_name: str | None = None
    jurisdiction_secrecy_score: float | None = None
    incorporated_on: str | None = None
    status: str | None = None
    registry_id: str | None = None
    address: Address | None = None
    direct_owners: list[DirectOwner] = []
    officers: list[Officer] = []
    holdings: list[Holding] = []
    sanctions: list[Sanction] = []


class PersonProfile(BaseModel):
    id: str
    name: str
    nationality: str | None = None
    birth_year: int | None = None
    is_pep: bool = False
    address: Address | None = None
    holdings: list[Holding] = []
    sanctions: list[Sanction] = []


class ContributingPath(BaseModel):
    """One chain from a beneficial owner down to the company."""

    percentage: float
    hop_ids: list[str]
    hop_names: list[str]
    edge_percentages: list[float]


class BeneficialOwner(BaseModel):
    id: str
    name: str
    nationality: str | None = None
    is_pep: bool = False
    effective_percentage: float
    path_count: int
    is_sanctioned: bool = False
    sanctions: list[Sanction] = []
    contributing_paths: list[ContributingPath] = []


class BeneficialOwnershipResponse(BaseModel):
    company_id: str
    company_name: str
    threshold: float
    max_depth: int
    owners: list[BeneficialOwner]
    #: Share of the company traced to any natural person within `max_depth`,
    #: regardless of threshold. A low value means the structure is opaque.
    attributed_percentage: float
    #: 100 - attributed. Ownership that dead-ends in corporate holders.
    unattributed_percentage: float
    below_threshold_count: int


class ExposedParty(BaseModel):
    """A party whose holding in the target company carries a risk flag."""

    id: str
    name: str
    type: str
    effective_percentage: float
    is_pep: bool = False
    sanctions: list[Sanction] = []
    #: Names along the shortest counted chain from this party to the company.
    shortest_chain: list[str] = []


class OwnershipCycle(BaseModel):
    hops: int
    member_ids: list[str]
    member_names: list[str]


class SecrecyHop(BaseModel):
    id: str
    name: str
    jurisdiction_code: str
    jurisdiction_name: str
    secrecy_score: float


class RiskSignal(BaseModel):
    code: str
    severity: str  # "high" | "medium" | "info"
    title: str
    detail: str


class RiskAssessment(BaseModel):
    company_id: str
    company_name: str
    max_depth: int
    control_threshold: float
    sanctioned_ownership_percentage: float
    is_blocked: bool
    sanctioned_contributors: list[ExposedParty] = []
    pep_owners: list[ExposedParty] = []
    cycles: list[OwnershipCycle] = []
    secrecy_hops: list[SecrecyHop] = []
    signals: list[RiskSignal] = []


class GraphNode(BaseModel):
    id: str
    name: str
    type: str
    jurisdiction: str | None = None
    is_sanctioned: bool = False
    is_pep: bool = False
    is_root: bool = False


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    percentage: float


class GraphView(BaseModel):
    root_id: str
    max_depth: int
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    truncated: bool = False


class ControlRoute(BaseModel):
    to_a: list[str]
    to_b: list[str]
    to_a_edges: list[str]
    to_b_edges: list[str]


class SharedController(BaseModel):
    id: str
    name: str
    is_pep: bool = False
    closest_distance: int
    routes: list[ControlRoute] = []


class SharedControlResponse(BaseModel):
    company_a: EntitySummary
    company_b: EntitySummary
    controllers: list[SharedController]


class AddressOccupant(BaseModel):
    id: str
    name: str


class SharedAddress(BaseModel):
    address_id: str
    line: str | None = None
    city: str | None = None
    country_code: str | None = None
    occupant_count: int
    occupants: list[AddressOccupant]


class DatasetStats(BaseModel):
    companies: int
    people: int
    ownership_edges: int
    officerships: int
    sanctioned_entities: int


class DatabaseHealth(BaseModel):
    connected: bool
    error: str | None = None


class HealthResponse(BaseModel):
    status: str  # "ok" | "degraded"
    database: DatabaseHealth
