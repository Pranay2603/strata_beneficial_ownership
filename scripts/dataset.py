"""Construction of the synthetic corporate registry.

ALL DATA IS FICTIONAL. Entity names, people, sanctions designations and PEP
flags are invented. Nothing here corresponds to a real company or person, and
the sanctions programmes, while named after real regimes, contain no real
listings. Rendering fabricated sanctions data against real names would be
defamatory, so no real names are used.

The dataset is built in two parts:

**Curated scenarios** — a small set of hand-authored structures, one per query
the application demonstrates. Each exists to make a specific behaviour
reproducible: a diamond that reconverges, a sanctions aggregate that crosses
50%, one that lands just under it, a genuine ownership cycle, a chain that
dead-ends in nominee companies. These are the demo entry points, and their
numbers are stable across reseeds.

**Background population** — a procedurally generated registry that puts the
scenarios in a realistic context and takes the graph to the scale the free tier
is sized for. Generated from a fixed seed, so a reseed reproduces it exactly.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

RANDOM_SEED = 20260814

# Enough to exercise the traversals at a realistic scale while staying well
# inside the free c0 instance's 1 GB disk and 256 MB of RAM.
BACKGROUND_GROUPS = 240


# --------------------------------------------------------------------------
# Reference data
# --------------------------------------------------------------------------

# `secrecyScore` is a synthetic 0-100 opacity rating, loosely modelled on the
# idea behind the Tax Justice Network's Financial Secrecy Index. It lives on a
# Jurisdiction node rather than as a property on Company so that "how opaque is
# this structure" is answered by walking the graph.
JURISDICTIONS: list[dict[str, Any]] = [
    {"code": "GB", "name": "United Kingdom", "secrecyScore": 45.0},
    {"code": "US", "name": "United States", "secrecyScore": 55.0},
    {"code": "DE", "name": "Germany", "secrecyScore": 40.0},
    {"code": "FR", "name": "France", "secrecyScore": 42.0},
    {"code": "IE", "name": "Ireland", "secrecyScore": 58.0},
    {"code": "NL", "name": "Netherlands", "secrecyScore": 60.0},
    {"code": "SG", "name": "Singapore", "secrecyScore": 65.0},
    {"code": "LU", "name": "Luxembourg", "secrecyScore": 70.0},
    {"code": "MT", "name": "Malta", "secrecyScore": 71.0},
    {"code": "CY", "name": "Cyprus", "secrecyScore": 72.0},
    {"code": "CH", "name": "Switzerland", "secrecyScore": 74.0},
    {"code": "AE", "name": "United Arab Emirates", "secrecyScore": 78.0},
    {"code": "PA", "name": "Panama", "secrecyScore": 82.0},
    {"code": "KY", "name": "Cayman Islands", "secrecyScore": 85.0},
    {"code": "SC", "name": "Seychelles", "secrecyScore": 86.0},
    {"code": "VG", "name": "British Virgin Islands", "secrecyScore": 88.0},
]

TRANSPARENT_CODES = ["GB", "US", "DE", "FR", "IE", "NL", "SG"]
SECRECY_CODES = ["LU", "MT", "CY", "CH", "AE", "PA", "KY", "SC", "VG"]

SANCTIONS_PROGRAMS: list[dict[str, Any]] = [
    {
        "id": "prog-ofac-sdn",
        "name": "Specially Designated Nationals List",
        "authority": "US Department of the Treasury (OFAC)",
    },
    {
        "id": "prog-eu-cfsp",
        "name": "EU Consolidated Financial Sanctions List",
        "authority": "Council of the European Union",
    },
    {
        "id": "prog-uk-ofsi",
        "name": "UK Sanctions List",
        "authority": "HM Treasury (OFSI)",
    },
]

OFFICER_ROLES = [
    "Director",
    "Managing Director",
    "Company Secretary",
    "Chief Executive Officer",
    "Chief Financial Officer",
    "Non-Executive Director",
]

COMPANY_STATUSES = ["Active", "Active", "Active", "Active", "Dormant", "In liquidation"]


@dataclass
class Dataset:
    jurisdictions: list[dict[str, Any]] = field(default_factory=list)
    programs: list[dict[str, Any]] = field(default_factory=list)
    addresses: list[dict[str, Any]] = field(default_factory=list)
    companies: list[dict[str, Any]] = field(default_factory=list)
    people: list[dict[str, Any]] = field(default_factory=list)
    ownership: list[dict[str, Any]] = field(default_factory=list)
    officerships: list[dict[str, Any]] = field(default_factory=list)
    sanctions: list[dict[str, Any]] = field(default_factory=list)
    registrations: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> str:
        nodes = (
            len(self.jurisdictions) + len(self.programs) + len(self.addresses)
            + len(self.companies) + len(self.people)
        )
        rels = (
            len(self.ownership) + len(self.officerships) + len(self.sanctions)
            + len(self.registrations) + len(self.companies)  # INCORPORATED_IN
        )
        return (
            f"{len(self.companies)} companies, {len(self.people)} people, "
            f"{len(self.addresses)} addresses -> ~{nodes} nodes / ~{rels} relationships"
        )


# --------------------------------------------------------------------------
# Builders
# --------------------------------------------------------------------------


def company(
    cid: str,
    name: str,
    jurisdiction: str,
    *,
    incorporated_on: str = "2015-06-01",
    status: str = "Active",
    registry_id: str | None = None,
) -> dict[str, Any]:
    return {
        "id": cid,
        "name": name,
        "nameLower": name.lower(),
        "jurisdiction": jurisdiction,
        "incorporatedOn": incorporated_on,
        "status": status,
        "registryId": registry_id or f"{jurisdiction}-{abs(hash(cid)) % 9_000_000 + 1_000_000}",
    }


def person(
    pid: str,
    name: str,
    nationality: str,
    *,
    birth_year: int = 1970,
    is_pep: bool = False,
) -> dict[str, Any]:
    return {
        "id": pid,
        "name": name,
        "nameLower": name.lower(),
        "nationality": nationality,
        "birthYear": birth_year,
        "isPEP": is_pep,
    }


def owns(
    owner_id: str,
    company_id: str,
    percentage: float,
    *,
    since: str = "2018-03-15",
    source: str = "Companies registry filing",
) -> dict[str, Any]:
    return {
        "ownerId": owner_id,
        "companyId": company_id,
        "percentage": round(float(percentage), 2),
        "since": since,
        "source": source,
    }


def officer(
    person_id: str, company_id: str, role: str, appointed_on: str = "2019-01-10"
) -> dict[str, Any]:
    return {"personId": person_id, "companyId": company_id, "role": role, "appointedOn": appointed_on}


def sanction(entity_id: str, program_id: str, listed_on: str, reference: str) -> dict[str, Any]:
    return {
        "entityId": entity_id,
        "programId": program_id,
        "listedOn": listed_on,
        "programRef": reference,
    }


def address(aid: str, line: str, city: str, country: str) -> dict[str, Any]:
    return {"id": aid, "line": line, "city": city, "countryCode": country}


# --------------------------------------------------------------------------
# Curated scenarios
# --------------------------------------------------------------------------


def build_curated(data: Dataset) -> None:
    """Hand-authored structures, one per behaviour the application demonstrates."""

    # -- Addresses reused across scenarios (the shared-address signal) --------
    data.addresses += [
        address("addr-tortola-craigmuir", "Craigmuir Chambers, Road Town", "Tortola", "VG"),
        address("addr-london-cheapside", "41 Cheapside", "London", "GB"),
        address("addr-valletta-republic", "88 Republic Street", "Valletta", "MT"),
        address("addr-limassol-arch", "12 Archbishop Makarios III Avenue", "Limassol", "CY"),
        address("addr-berlin-friedrich", "204 Friedrichstrasse", "Berlin", "DE"),
        address("addr-lux-boulevard", "6 Boulevard Royal", "Luxembourg", "LU"),
    ]

    # -- Scenario 1: Meridian — a diamond that reconverges -------------------
    # Eleanor Vance reaches Meridian by four distinct chains. No single chain
    # exceeds 33%, and only summing across all four reveals she holds 100%.
    # This is the case a recursive CTE gets wrong if branches are not
    # re-aggregated where they meet.
    data.companies += [
        company("c-meridian-logistics", "Meridian Logistics Group plc", "GB",
                incorporated_on="2011-04-12"),
        company("c-brookfield-transport", "Brookfield Transport Holdings BV", "NL",
                incorporated_on="2013-09-02"),
        company("c-caldera-invest", "Caldera Investments Sarl", "LU",
                incorporated_on="2012-11-20"),
    ]
    data.people += [person("p-eleanor-vance", "Eleanor Vance", "GB", birth_year=1966)]
    data.ownership += [
        owns("c-brookfield-transport", "c-meridian-logistics", 55),
        owns("c-caldera-invest", "c-meridian-logistics", 30),
        owns("p-eleanor-vance", "c-meridian-logistics", 15),
        owns("c-caldera-invest", "c-brookfield-transport", 40),
        owns("p-eleanor-vance", "c-brookfield-transport", 60),
        owns("p-eleanor-vance", "c-caldera-invest", 100),
    ]
    data.officerships += [
        officer("p-eleanor-vance", "c-meridian-logistics", "Chief Executive Officer"),
    ]
    data.registrations += [
        {"entityId": "c-meridian-logistics", "addressId": "addr-london-cheapside"},
        {"entityId": "c-caldera-invest", "addressId": "addr-lux-boulevard"},
    ]

    # -- Scenario 2: Halcyon — the OFAC 50% rule, breached -------------------
    # The frontier rule earns its keep here. Dmitri Arsov is sanctioned AND owns
    # Tiberius, which is separately sanctioned. Counting both would report 111%.
    # Counting only the sanctioned party nearest the target on each chain gives
    # 45% (Tiberius direct) + 21% (Arsov via unsanctioned Selene) = 66%.
    data.companies += [
        company("c-halcyon-freight", "Halcyon Freight Ltd", "MT", incorporated_on="2016-02-08"),
        company("c-tiberius-holdings", "Tiberius Holdings Ltd", "CY",
                incorporated_on="2014-07-19"),
        company("c-selene-maritime", "Selene Maritime Inc", "VG", incorporated_on="2015-05-30"),
    ]
    data.people += [
        person("p-dmitri-arsov", "Dmitri Arsov", "CY", birth_year=1961),
        person("p-marcus-thorne", "Marcus Thorne", "MT", birth_year=1974),
    ]
    data.ownership += [
        owns("c-tiberius-holdings", "c-halcyon-freight", 45),
        owns("c-selene-maritime", "c-halcyon-freight", 35),
        owns("p-marcus-thorne", "c-halcyon-freight", 20),
        owns("p-dmitri-arsov", "c-selene-maritime", 60),
        owns("p-marcus-thorne", "c-selene-maritime", 40),
        owns("p-dmitri-arsov", "c-tiberius-holdings", 100),
    ]
    data.sanctions += [
        sanction("p-dmitri-arsov", "prog-ofac-sdn", "2022-04-06", "OFAC-SDN-FICTIONAL-11402"),
        sanction("p-dmitri-arsov", "prog-eu-cfsp", "2022-03-15", "EU-CFSP-FICTIONAL-2288"),
        sanction("c-tiberius-holdings", "prog-ofac-sdn", "2022-06-21", "OFAC-SDN-FICTIONAL-11733"),
    ]
    data.officerships += [officer("p-marcus-thorne", "c-halcyon-freight", "Director")]
    data.registrations += [
        {"entityId": "c-halcyon-freight", "addressId": "addr-valletta-republic"},
        {"entityId": "c-tiberius-holdings", "addressId": "addr-limassol-arch"},
        {"entityId": "c-selene-maritime", "addressId": "addr-tortola-craigmuir"},
    ]

    # -- Scenario 3: Kestrel — the near miss ---------------------------------
    # 79% x 62% = 48.98%. Just under the threshold, so not blocked, but a two
    # percentage point change in one holding flips the verdict. The boundary is
    # where this kind of screening actually gets interesting.
    data.companies += [
        company("c-kestrel-marine", "Kestrel Marine Services Ltd", "MT",
                incorporated_on="2017-10-03"),
        company("c-argo-shipping", "Argo Shipping Partners Ltd", "CY",
                incorporated_on="2016-08-14"),
    ]
    data.people += [
        person("p-ivan-petrov", "Ivan Petrov", "CY", birth_year=1969),
        person("p-helena-brandt", "Helena Brandt", "DE", birth_year=1978),
    ]
    data.ownership += [
        owns("c-argo-shipping", "c-kestrel-marine", 62),
        owns("p-helena-brandt", "c-kestrel-marine", 38),
        owns("p-ivan-petrov", "c-argo-shipping", 79),
        owns("p-helena-brandt", "c-argo-shipping", 21),
    ]
    data.sanctions += [
        sanction("p-ivan-petrov", "prog-ofac-sdn", "2023-01-30", "OFAC-SDN-FICTIONAL-12905"),
    ]
    data.registrations += [
        {"entityId": "c-kestrel-marine", "addressId": "addr-valletta-republic"},
        {"entityId": "c-argo-shipping", "addressId": "addr-limassol-arch"},
    ]

    # -- Scenario 4: Orpheus — circular shareholding -------------------------
    # Orpheus owns Eurydice owns Lyra owns Orpheus. Legal in some jurisdictions,
    # an obfuscation device in others, and the structure that breaks any naive
    # ownership calculation that does not guard against revisiting a node.
    data.companies += [
        company("c-orpheus-trading", "Orpheus Trading Sarl", "LU", incorporated_on="2014-01-22"),
        company("c-lyra-capital", "Lyra Capital Ltd", "CY", incorporated_on="2014-02-11"),
        company("c-eurydice-invest", "Eurydice Investments Inc", "VG",
                incorporated_on="2014-02-27"),
    ]
    data.people += [person("p-sofia-ionescu", "Sofia Ionescu", "LU", birth_year=1972)]
    data.ownership += [
        owns("c-lyra-capital", "c-orpheus-trading", 60),
        owns("c-eurydice-invest", "c-lyra-capital", 70),
        owns("c-orpheus-trading", "c-eurydice-invest", 55),
        owns("p-sofia-ionescu", "c-orpheus-trading", 40),
        owns("p-sofia-ionescu", "c-lyra-capital", 30),
        owns("p-sofia-ionescu", "c-eurydice-invest", 45),
    ]
    data.registrations += [
        {"entityId": "c-orpheus-trading", "addressId": "addr-lux-boulevard"},
        {"entityId": "c-eurydice-invest", "addressId": "addr-tortola-craigmuir"},
    ]

    # -- Scenario 5: Vantage Point — opacity, low attribution ----------------
    # Only 30% of this company traces to a natural person within the traversal
    # ceiling. The rest dead-ends in nominee companies. "We could not identify
    # the beneficial owner of 70% of this entity" is the finding.
    data.companies += [
        company("c-vantage-point", "Vantage Point Capital Ltd", "KY",
                incorporated_on="2019-03-05"),
        company("c-tortuga-nominees", "Tortuga Nominees Ltd", "VG", incorporated_on="2018-12-01"),
        company("c-mahe-trust", "Mahe Trust Services Ltd", "SC", incorporated_on="2018-11-14"),
        company("c-palma-fiduciary", "Palma Fiduciary SA", "PA", incorporated_on="2019-01-09"),
    ]
    data.people += [person("p-carlos-medina", "Carlos Medina", "PA", birth_year=1975)]
    data.ownership += [
        owns("c-tortuga-nominees", "c-vantage-point", 70),
        owns("c-palma-fiduciary", "c-vantage-point", 30),
        owns("c-mahe-trust", "c-tortuga-nominees", 100),
        owns("p-carlos-medina", "c-palma-fiduciary", 100),
    ]
    data.registrations += [
        {"entityId": "c-tortuga-nominees", "addressId": "addr-tortola-craigmuir"},
    ]

    # -- Scenario 6: Bramble / Thistle — shared control ----------------------
    # Rosalind Fairweather controls one company by ownership and the other by
    # officership. Finding her requires traversing two different edge types
    # interchangeably.
    data.companies += [
        company("c-bramble-co", "Bramble & Co Ltd", "GB", incorporated_on="2013-05-16"),
        company("c-thistle-retail", "Thistle Retail Group Ltd", "GB",
                incorporated_on="2012-09-28"),
        company("c-heather-group", "Heather Group Holdings Ltd", "GB",
                incorporated_on="2010-04-04"),
    ]
    data.people += [
        person("p-rosalind-fairweather", "Rosalind Fairweather", "GB", birth_year=1968),
        person("p-duncan-mcallister", "Duncan McAllister", "GB", birth_year=1971),
    ]
    data.ownership += [
        owns("p-rosalind-fairweather", "c-bramble-co", 55),
        owns("p-duncan-mcallister", "c-bramble-co", 45),
        owns("c-heather-group", "c-thistle-retail", 80),
        owns("p-duncan-mcallister", "c-thistle-retail", 20),
        owns("p-rosalind-fairweather", "c-heather-group", 100),
    ]
    data.officerships += [
        officer("p-rosalind-fairweather", "c-thistle-retail", "Non-Executive Director"),
        officer("p-duncan-mcallister", "c-bramble-co", "Director"),
    ]
    data.registrations += [
        {"entityId": "c-bramble-co", "addressId": "addr-london-cheapside"},
        {"entityId": "c-thistle-retail", "addressId": "addr-london-cheapside"},
    ]

    # -- Scenario 7: Sable / Onyx — shared registered office -----------------
    data.companies += [
        company("c-sable-ventures", "Sable Ventures Ltd", "VG", incorporated_on="2020-06-11"),
        company("c-onyx-nominees", "Onyx Nominees Ltd", "VG", incorporated_on="2020-06-11"),
    ]
    data.registrations += [
        {"entityId": "c-sable-ventures", "addressId": "addr-tortola-craigmuir"},
        {"entityId": "c-onyx-nominees", "addressId": "addr-tortola-craigmuir"},
    ]
    data.ownership += [
        owns("c-onyx-nominees", "c-sable-ventures", 100),
    ]

    # -- Scenario 8: Northwind — the clean case ------------------------------
    # Two named owners, one transparent jurisdiction, no flags. The application
    # needs a case where the answer is "nothing here", and the interface has to
    # render that as confidently as it renders a hit.
    data.companies += [
        company("c-northwind-renewables", "Northwind Renewables GmbH", "DE",
                incorporated_on="2017-07-25"),
    ]
    data.people += [
        person("p-anke-richter", "Anke Richter", "DE", birth_year=1980),
        person("p-johan-vogel", "Johan Vogel", "DE", birth_year=1977),
    ]
    data.ownership += [
        owns("p-anke-richter", "c-northwind-renewables", 60),
        owns("p-johan-vogel", "c-northwind-renewables", 40),
    ]
    data.officerships += [
        officer("p-anke-richter", "c-northwind-renewables", "Managing Director"),
    ]
    data.registrations += [
        {"entityId": "c-northwind-renewables", "addressId": "addr-berlin-friedrich"},
    ]

    # -- Scenario 9: Aurelia — politically exposed person --------------------
    data.companies += [
        company("c-aurelia-power", "Aurelia Power Holdings plc", "GB",
                incorporated_on="2015-11-30"),
        company("c-danube-energy", "Danube Energy Ltd", "CY", incorporated_on="2015-08-18"),
    ]
    data.people += [
        person("p-vasile-antonescu", "Vasile Antonescu", "RO", birth_year=1964, is_pep=True),
        person("p-mirela-dobre", "Mirela Dobre", "RO", birth_year=1981),
    ]
    data.ownership += [
        owns("c-danube-energy", "c-aurelia-power", 65),
        owns("p-vasile-antonescu", "c-aurelia-power", 35),
        owns("p-vasile-antonescu", "c-danube-energy", 40),
        owns("p-mirela-dobre", "c-danube-energy", 60),
    ]
    data.registrations += [
        {"entityId": "c-aurelia-power", "addressId": "addr-london-cheapside"},
        {"entityId": "c-danube-energy", "addressId": "addr-limassol-arch"},
    ]


# --------------------------------------------------------------------------
# Background population
# --------------------------------------------------------------------------

FIRST_NAMES = [
    "Adrian", "Beatrix", "Callum", "Delphine", "Emeric", "Freya", "Gideon", "Halina",
    "Ingrid", "Jarek", "Katarina", "Lorcan", "Magda", "Niall", "Orla", "Piotr",
    "Quentin", "Rosa", "Stellan", "Tomas", "Ulrike", "Viktor", "Wren", "Xavier",
    "Yara", "Zofia", "Bram", "Cosima", "Dorian", "Elke", "Fintan", "Greta",
    "Hugo", "Ilse", "Janek", "Kirsten", "Lukas", "Mira", "Nadia", "Oskar",
]

LAST_NAMES = [
    "Ashcombe", "Baranowski", "Calderon", "Duchamp", "Eriksen", "Falkner", "Grimaldi",
    "Halvorsen", "Ibsen", "Jankowski", "Kowalczyk", "Lindqvist", "Marchetti", "Novak",
    "Okonkwo", "Pardo", "Quintero", "Rasmussen", "Sandoval", "Tikhonov", "Ulriksen",
    "Valdez", "Wexford", "Yilmaz", "Zabala", "Brennan", "Castellan", "Draeger",
    "Engström", "Fontaine", "Gallagher", "Hoffmann", "Ivarsson", "Jeong", "Kaminski",
]

COMPANY_PREFIXES = [
    "Alder", "Beacon", "Cobalt", "Drayton", "Ellery", "Fenwick", "Granite", "Harrow",
    "Ironwood", "Juniper", "Kingsley", "Larkspur", "Marlow", "Nightingale", "Oakhurst",
    "Pemberton", "Quarry", "Redcliff", "Stonebridge", "Thornbury", "Ulster", "Verity",
    "Wexley", "Yardley", "Zephyr", "Ambleside", "Barrow", "Clearwater", "Dunmore",
    "Eastgate", "Foxglove", "Glenmore", "Hartfield", "Inglewood", "Kestrel", "Lockwood",
]

COMPANY_SUFFIXES = [
    "Holdings", "Capital", "Ventures", "Industries", "Partners", "Group", "Trading",
    "Investments", "Resources", "Logistics", "Properties", "Technologies", "Energy",
    "Maritime", "Agri", "Media", "Pharma", "Consulting",
]

LEGAL_FORMS = {
    "GB": "Ltd", "US": "Inc", "DE": "GmbH", "FR": "SAS", "IE": "DAC", "NL": "BV",
    "SG": "Pte Ltd", "LU": "Sarl", "MT": "Ltd", "CY": "Ltd", "CH": "AG", "AE": "FZE",
    "PA": "SA", "KY": "Ltd", "SC": "Ltd", "VG": "Inc",
}

# Streets are per-jurisdiction rather than drawn from one global pool: a
# registered office at "122 Bahnhofstrasse, New York" is the kind of detail that
# makes generated data read as generated.
STREETS = {
    "GB": ["Cheapside", "Kingsway", "Old Bailey Court", "Fenchurch Street"],
    "US": ["Orange Street", "Market Street", "Corporate Trust Center"],
    "DE": ["Bahnhofstrasse", "Kaiserstrasse", "Friedrichstrasse"],
    "FR": ["Rue des Capucins", "Avenue Kléber", "Rue de la Paix"],
    "IE": ["Merrion Square", "Grand Canal Quay", "Harcourt Street"],
    "NL": ["Herengracht", "Keizersgracht", "Zuidplein"],
    "SG": ["Marina Boulevard", "Robinson Road", "Cecil Street"],
    "LU": ["Boulevard Royal", "Rue Sainte-Zithe", "Avenue Monterey"],
    "MT": ["Republic Street", "Tower Road", "Old Bakery Street"],
    "CY": ["Archbishop Makarios III Avenue", "Themistokli Dervi", "Griva Digeni"],
    "CH": ["Bahnhofstrasse", "Baarerstrasse", "Rue du Rhône"],
    "AE": ["Sheikh Zayed Road", "Al Fahidi Street", "Marina Walk"],
    "PA": ["Calle 50", "Avenida Balboa", "Via España"],
    "KY": ["Ugland House, South Church Street", "Elgin Avenue", "West Bay Road"],
    "SC": ["Francis Rachel Street", "Independence Avenue", "Providence Estate"],
    "VG": ["Craigmuir Chambers, Road Town", "Waterfront Drive", "Wickhams Cay"],
}

CITIES = {
    "GB": ["London", "Manchester", "Edinburgh"], "US": ["Wilmington", "New York"],
    "DE": ["Berlin", "Frankfurt"], "FR": ["Paris", "Lyon"], "IE": ["Dublin"],
    "NL": ["Amsterdam", "Rotterdam"], "SG": ["Singapore"], "LU": ["Luxembourg"],
    "MT": ["Valletta", "Sliema"], "CY": ["Limassol", "Nicosia"], "CH": ["Zug", "Geneva"],
    "AE": ["Dubai"], "PA": ["Panama City"], "KY": ["George Town"], "SC": ["Victoria"],
    "VG": ["Tortola"],
}


def build_background(data: Dataset, rng: random.Random, groups: int) -> None:
    """Generate a registry of ownership groups around the curated scenarios."""
    people_pool: list[str] = []
    holdco_pool: list[str] = []

    # A small pool of addresses, deliberately smaller than the company count so
    # that reuse — and therefore shared-office clusters — arises naturally.
    for index in range(320):
        code = rng.choice(TRANSPARENT_CODES + SECRECY_CODES)
        data.addresses.append(
            address(
                f"addr-bg-{index:04d}",
                f"{rng.randint(1, 240)} {rng.choice(STREETS[code])}",
                rng.choice(CITIES[code]),
                code,
            )
        )
    address_ids = [item["id"] for item in data.addresses]

    def new_person() -> str:
        index = len(people_pool)
        pid = f"p-bg-{index:04d}"
        nationality = rng.choice(TRANSPARENT_CODES + SECRECY_CODES)
        data.people.append(
            person(
                pid,
                f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
                nationality,
                birth_year=rng.randint(1945, 1995),
                is_pep=rng.random() < 0.035,
            )
        )
        people_pool.append(pid)
        return pid

    def new_company(index: int, secrecy_bias: float) -> str:
        cid = f"c-bg-{index:04d}"
        code = rng.choice(SECRECY_CODES if rng.random() < secrecy_bias else TRANSPARENT_CODES)
        name = f"{rng.choice(COMPANY_PREFIXES)} {rng.choice(COMPANY_SUFFIXES)} {LEGAL_FORMS[code]}"
        data.companies.append(
            company(
                cid,
                name,
                code,
                incorporated_on=f"{rng.randint(2004, 2023)}-{rng.randint(1, 12):02d}-"
                                f"{rng.randint(1, 28):02d}",
                status=rng.choice(COMPANY_STATUSES),
            )
        )
        data.registrations.append({"entityId": cid, "addressId": rng.choice(address_ids)})
        return cid

    counter = 0
    for _ in range(groups):
        # Ultimate owners
        owners = [new_person() for _ in range(rng.randint(1, 3))]

        holdco = new_company(counter, secrecy_bias=0.55)
        counter += 1
        holdco_pool.append(holdco)

        for owner_id, share in zip(owners, _split(100.0, len(owners), rng)):
            data.ownership.append(owns(owner_id, holdco, share))

        # An intermediate layer roughly half the time, which is what gives the
        # dataset chains long enough for multi-hop traversal to matter.
        parents = [holdco]
        if rng.random() < 0.5:
            mid = new_company(counter, secrecy_bias=0.7)
            counter += 1
            data.ownership.append(owns(holdco, mid, round(rng.uniform(60, 100), 2)))
            parents.append(mid)

        for _ in range(rng.randint(2, 4)):
            operating = new_company(counter, secrecy_bias=0.2)
            counter += 1
            parent = rng.choice(parents)
            primary = round(rng.uniform(45, 100), 2)
            data.ownership.append(owns(parent, operating, primary))

            # Occasional minority stake held by an unrelated group, producing
            # the cross-links that make ownership a graph rather than a forest.
            if primary < 90 and holdco_pool and rng.random() < 0.35:
                outsider = rng.choice(holdco_pool)
                if outsider != parent:
                    data.ownership.append(
                        owns(outsider, operating, round(100 - primary, 2))
                    )

            for _ in range(rng.randint(1, 3)):
                data.officerships.append(
                    officer(
                        rng.choice(people_pool),
                        operating,
                        rng.choice(OFFICER_ROLES),
                        appointed_on=f"{rng.randint(2015, 2024)}-"
                                     f"{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
                    )
                )

    _apply_background_sanctions(data, rng, people_pool)


def _apply_background_sanctions(
    data: Dataset, rng: random.Random, people_pool: list[str]
) -> None:
    program_ids = [item["id"] for item in data.programs]
    company_ids = [item["id"] for item in data.companies if item["id"].startswith("c-bg-")]

    for pid in rng.sample(people_pool, k=max(1, int(len(people_pool) * 0.015))):
        data.sanctions.append(
            sanction(
                pid,
                rng.choice(program_ids),
                f"{rng.randint(2018, 2025)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
                f"FICTIONAL-{rng.randint(10000, 99999)}",
            )
        )

    for cid in rng.sample(company_ids, k=max(1, int(len(company_ids) * 0.01))):
        data.sanctions.append(
            sanction(
                cid,
                rng.choice(program_ids),
                f"{rng.randint(2018, 2025)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
                f"FICTIONAL-{rng.randint(10000, 99999)}",
            )
        )


def _split(total: float, parts: int, rng: random.Random) -> list[float]:
    """Split a total into `parts` positive shares that sum exactly to it."""
    if parts == 1:
        return [round(total, 2)]
    cuts = sorted(rng.uniform(0.15, 0.85) for _ in range(parts - 1))
    shares: list[float] = []
    previous = 0.0
    for cut in cuts:
        shares.append(round((cut - previous) * total, 2))
        previous = cut
    shares.append(round(total - sum(shares), 2))
    return shares


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------


def build_dataset(background_groups: int = BACKGROUND_GROUPS) -> Dataset:
    rng = random.Random(RANDOM_SEED)
    data = Dataset(
        jurisdictions=list(JURISDICTIONS),
        programs=list(SANCTIONS_PROGRAMS),
    )
    build_curated(data)
    if background_groups > 0:
        build_background(data, rng, background_groups)
    return data
