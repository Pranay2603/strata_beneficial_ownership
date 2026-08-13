"""Every Cypher statement in the application, in one place.

Two conventions hold throughout:

**All values arrive as parameters.** No query is assembled by string
concatenation or interpolation, so no user input can alter query structure.

**Traversal depth is a literal, filtered by a parameter.** Cypher does not
permit a parameter inside variable-length bounds — ``[:OWNS*1..$depth]`` is a
syntax error. The obvious workaround is to interpolate the number into the
query text, which reintroduces exactly the string-building this codebase
avoids. Instead the pattern is bounded by the literal :data:`TRAVERSAL_CEILING`
and the caller's depth is applied as ``length(path) <= $max_depth``. The
statements stay constant, and the traversal stays bounded — which matters on a
256 MB instance where an unbounded expansion is an out-of-memory error.
"""

from __future__ import annotations

# Must match the literal upper bound written into every `*1..N` pattern below.
# `Settings.max_traversal_depth` is clamped to this at the service layer.
TRAVERSAL_CEILING = 6


def clamp_depth(requested: int | None, configured_max: int) -> int:
    """Resolve an effective traversal depth.

    Bounded by the configured maximum and, above that, by the literal written
    into the Cypher patterns. A request for depth 50 cannot widen the traversal
    past what the statements themselves allow.
    """
    ceiling = min(configured_max, TRAVERSAL_CEILING)
    if requested is None:
        return ceiling
    return max(1, min(requested, ceiling))


# --------------------------------------------------------------------------
# Search and profile
# --------------------------------------------------------------------------

SEARCH_ENTITIES = """
MATCH (c:Company)
WHERE c.nameLower CONTAINS $q
RETURN c.id AS id, c.name AS name, 'Company' AS type,
       c.jurisdiction AS jurisdiction, c.status AS status
ORDER BY c.name
LIMIT $limit
UNION
MATCH (p:Person)
WHERE p.nameLower CONTAINS $q
RETURN p.id AS id, p.name AS name, 'Person' AS type,
       p.nationality AS jurisdiction, null AS status
ORDER BY p.name
LIMIT $limit
"""

COMPANY_IDENTITY = """
MATCH (c:Company {id: $company_id})
RETURN c.id AS id, c.name AS name, 'Company' AS type,
       c.jurisdiction AS jurisdiction, c.status AS status
"""

COMPANY_PROFILE = """
MATCH (c:Company {id: $company_id})
OPTIONAL MATCH (c)-[:INCORPORATED_IN]->(j:Jurisdiction)
OPTIONAL MATCH (c)-[:REGISTERED_AT]->(addr:Address)
RETURN c.id            AS id,
       c.name          AS name,
       c.jurisdiction  AS jurisdictionCode,
       c.incorporatedOn AS incorporatedOn,
       c.status        AS status,
       c.registryId    AS registryId,
       j.name          AS jurisdictionName,
       j.secrecyScore  AS jurisdictionSecrecyScore,
       addr.id         AS addressId,
       addr.line       AS addressLine,
       addr.city       AS addressCity,
       addr.countryCode AS addressCountry
"""

DIRECT_OWNERS = """
MATCH (owner)-[r:OWNS]->(c:Company {id: $company_id})
RETURN owner.id            AS id,
       owner.name          AS name,
       labels(owner)[0]    AS type,
       r.percentage        AS percentage,
       r.since             AS since,
       r.source            AS source
ORDER BY r.percentage DESC
"""

DIRECT_HOLDINGS = """
MATCH (owner {id: $entity_id})-[r:OWNS]->(c:Company)
RETURN c.id         AS id,
       c.name       AS name,
       c.jurisdiction AS jurisdiction,
       r.percentage AS percentage
ORDER BY r.percentage DESC
"""

OFFICERS_OF_COMPANY = """
MATCH (p:Person)-[r:OFFICER_OF]->(c:Company {id: $company_id})
RETURN p.id   AS id,
       p.name AS name,
       p.isPEP AS isPEP,
       r.role AS role,
       r.appointedOn AS appointedOn
ORDER BY r.role, p.name
"""

PERSON_PROFILE = """
MATCH (p:Person {id: $person_id})
OPTIONAL MATCH (p)-[:REGISTERED_AT]->(addr:Address)
RETURN p.id          AS id,
       p.name        AS name,
       p.nationality AS nationality,
       p.birthYear   AS birthYear,
       p.isPEP       AS isPEP,
       addr.line     AS addressLine,
       addr.city     AS addressCity,
       addr.countryCode AS addressCountry
"""


# --------------------------------------------------------------------------
# Beneficial ownership — the headline traversal
# --------------------------------------------------------------------------

# Effective ownership of a company by natural persons.
#
# A share held through a chain is the product of the percentages along it, and a
# person reachable by several distinct chains holds the sum of those products.
# `reduce` computes the product per path; `sum` aggregates across the paths that
# reconverge on the same person.
#
# This is the query a relational schema handles badly. A recursive CTE can walk
# the hierarchy, but carrying a running product down each branch, re-aggregating
# where branches meet, and still returning the individual chains as evidence
# turns into a query nobody wants to maintain.
#
# Every reachable natural person is returned, not only those above the reporting
# threshold, because the caller also needs the total share attributable to
# identified individuals. "We could only account for 62% of this company" is
# itself a finding, and it is lost if the database filters the tail away.
EFFECTIVE_OWNERSHIP = """
MATCH path = (owner:Person)-[:OWNS*1..6]->(target:Company {id: $company_id})
WHERE length(path) <= $max_depth
WITH owner, path,
     reduce(share = 1.0, r IN relationships(path) | share * r.percentage / 100.0) AS pathShare
ORDER BY pathShare DESC
WITH owner,
     sum(pathShare) * 100.0 AS effectivePercentage,
     count(path) AS pathCount,
     collect({
       percentage: pathShare * 100.0,
       hops:       [n IN nodes(path) | n.id],
       hopNames:   [n IN nodes(path) | n.name],
       edges:      [r IN relationships(path) | r.percentage]
     })[0..$max_paths_per_owner] AS contributingPaths
RETURN owner.id     AS id,
       owner.name   AS name,
       owner.nationality AS nationality,
       owner.isPEP  AS isPEP,
       effectivePercentage,
       pathCount,
       contributingPaths
ORDER BY effectivePercentage DESC
"""

# Every bounded ownership chain reaching the company, from any holder type.
# Feeds the sanctions rule (which needs to know where sanctioned parties sit
# along each chain) and the "why" breakdown in the UI.
OWNERSHIP_PATHS = """
MATCH path = (owner)-[:OWNS*1..6]->(target:Company {id: $company_id})
WHERE length(path) <= $max_depth
WITH path,
     reduce(share = 1.0, r IN relationships(path) | share * r.percentage / 100.0) AS pathShare
ORDER BY pathShare DESC
LIMIT $path_limit
RETURN [n IN nodes(path) | n.id]         AS nodeIds,
       [n IN nodes(path) | n.name]       AS nodeNames,
       [n IN nodes(path) | labels(n)[0]] AS nodeTypes,
       [r IN relationships(path) | r.percentage] AS percentages,
       pathShare * 100.0                 AS effectivePercentage
"""

# Sanctions and PEP status for a known set of entities.
#
# Kept separate from the traversal on purpose. OFAC's 50% rule aggregates the
# holdings of blocked parties, and deciding which parties to count when one
# blocked party sits above another is fiddly enough to deserve tested Python
# rather than a clause nested three levels into a path predicate. The database
# does the traversal; the rule is applied where it can be unit tested.
# Split by label rather than matching a bare `(e)`: `id` uniqueness constraints
# are per-label, so an unlabelled match cannot use them and degrades to a full
# node scan. `collect` discards nulls, so an unsanctioned entity yields [].
RISK_FLAGS_FOR_ENTITIES = """
MATCH (e:Company)
WHERE e.id IN $ids
OPTIONAL MATCH (e)-[s:SANCTIONED_BY]->(prog:SanctionsProgram)
RETURN e.id AS id,
       'Company' AS type,
       false AS isPEP,
       collect(CASE WHEN prog IS NULL THEN null ELSE {
         programId: prog.id,
         program:   prog.name,
         authority: prog.authority,
         listedOn:  s.listedOn,
         reference: s.programRef
       } END) AS sanctions
UNION
MATCH (e:Person)
WHERE e.id IN $ids
OPTIONAL MATCH (e)-[s:SANCTIONED_BY]->(prog:SanctionsProgram)
RETURN e.id AS id,
       'Person' AS type,
       coalesce(e.isPEP, false) AS isPEP,
       collect(CASE WHEN prog IS NULL THEN null ELSE {
         programId: prog.id,
         program:   prog.name,
         authority: prog.authority,
         listedOn:  s.listedOn,
         reference: s.programRef
       } END) AS sanctions
"""


# --------------------------------------------------------------------------
# Risk signals
# --------------------------------------------------------------------------

# Circular shareholding: a company that ultimately owns itself. Legal in some
# jurisdictions, a classic obfuscation device in others, and a trap for any
# naive ownership calculation.
#
# The obvious formulation is `MATCH (c:Company)-[:OWNS*2..6]->(c)`, binding the
# same variable at both ends. That works on Neo4j and matches nothing at all on
# CognoDB, because the two engines differ on what a variable-length path may
# revisit: Neo4j enforces relationship uniqueness, so a *node* may repeat and
# the path can close on itself, while CognoDB enforces node uniqueness, so a
# path can never return to somewhere it has been. Verified directly — from
# Orpheus, `[:OWNS*2]` returns a path and `[:OWNS*3]`, which would close the
# loop, returns nothing.
#
# So the loop is matched in two pieces: an open chain whose nodes are all
# distinct, then the single closing edge back to the start. This is portable —
# it means the same thing on both engines — and it is why `hops` is the chain
# length plus one, and why `memberNames` lists each member once rather than
# repeating the origin at the end.
CIRCULAR_OWNERSHIP = """
MATCH chain = (c:Company)-[:OWNS*1..5]->(last:Company)
MATCH (last)-[:OWNS]->(c)
WITH c, chain, length(chain) + 1 AS hops
ORDER BY hops ASC, c.name ASC
RETURN c.id   AS id,
       c.name AS name,
       hops,
       [n IN nodes(chain) | n.name] AS memberNames,
       [n IN nodes(chain) | n.id]   AS memberIds
LIMIT $limit
"""

CIRCULAR_OWNERSHIP_FOR_COMPANY = """
MATCH chain = (c:Company {id: $company_id})-[:OWNS*1..5]->(last:Company)
MATCH (last)-[:OWNS]->(c)
WITH chain, length(chain) + 1 AS hops
ORDER BY hops ASC
RETURN hops,
       [n IN nodes(chain) | n.name] AS memberNames,
       [n IN nodes(chain) | n.id]   AS memberIds
LIMIT $limit
"""

# Ownership chains that pass through high-secrecy jurisdictions. The score lives
# on a Jurisdiction node rather than as a property on Company so that "how
# opaque is this structure" is answered by walking the graph.
SECRECY_ROUTING = """
MATCH path = (owner:Person)-[:OWNS*1..6]->(target:Company {id: $company_id})
WHERE length(path) <= $max_depth
UNWIND nodes(path) AS hop
MATCH (hop)-[:INCORPORATED_IN]->(j:Jurisdiction)
WHERE j.secrecyScore >= $min_secrecy_score
RETURN DISTINCT hop.id  AS id,
       hop.name         AS name,
       j.code           AS jurisdictionCode,
       j.name           AS jurisdictionName,
       j.secrecyScore   AS secrecyScore
ORDER BY secrecyScore DESC, name
"""


# --------------------------------------------------------------------------
# Cross-entity analysis
# --------------------------------------------------------------------------

# People who control both companies, through ownership or officership, at any
# depth up to the ceiling.
#
# The second query a relational schema handles badly, and for a different
# reason than the first: it traverses two different edge types uniformly. In
# SQL, `OWNS` and `OFFICER_OF` are separate tables, so "any control path of
# length <= 4" becomes a UNION over every combination of hop count and edge
# type at each position. Here it is one pattern.
SHARED_CONTROLLERS = """
MATCH pathA = (p:Person)-[:OWNS|OFFICER_OF*1..4]->(a:Company {id: $company_a})
MATCH pathB = (p)-[:OWNS|OFFICER_OF*1..4]->(b:Company {id: $company_b})
WITH p, pathA, pathB, length(pathA) + length(pathB) AS totalHops
ORDER BY totalHops ASC
WITH p,
     min(totalHops) AS closestDistance,
     collect({
       toA:      [n IN nodes(pathA) | n.name],
       toB:      [n IN nodes(pathB) | n.name],
       toAEdges: [r IN relationships(pathA) | type(r)],
       toBEdges: [r IN relationships(pathB) | type(r)]
     })[0..3] AS routes
RETURN p.id    AS id,
       p.name  AS name,
       p.isPEP AS isPEP,
       closestDistance,
       routes
ORDER BY closestDistance ASC, name ASC
LIMIT $limit
"""

# Distinct companies registered to the same address. Two nominally unrelated
# entities sharing a registered office is a routine red flag, and it is a
# different traversal shape: two hops through a shared node rather than a
# descent down a chain.
SHARED_ADDRESSES = """
MATCH (addr:Address)<-[:REGISTERED_AT]-(c:Company)
WITH addr, collect(DISTINCT c) AS companies
WITH addr, companies, size(companies) AS occupantCount
WHERE occupantCount >= $min_occupants
RETURN addr.id          AS addressId,
       addr.line        AS line,
       addr.city        AS city,
       addr.countryCode AS countryCode,
       occupantCount,
       [c IN companies | {id: c.id, name: c.name}] AS occupants
ORDER BY occupantCount DESC, line
LIMIT $limit
"""


# --------------------------------------------------------------------------
# Visualisation
# --------------------------------------------------------------------------

# The ownership cascade above a company, as a node/edge list for the graph view.
# Returns only the ownership backbone; sanction and PEP decoration is applied
# from `RISK_FLAGS_FOR_ENTITIES` so this query stays a single clean traversal.
OWNERSHIP_SUBGRAPH = """
MATCH path = (owner)-[:OWNS*1..6]->(target:Company {id: $company_id})
WHERE length(path) <= $max_depth
UNWIND relationships(path) AS rel
WITH DISTINCT rel
WITH startNode(rel) AS source, endNode(rel) AS target, rel
RETURN source.id         AS sourceId,
       source.name       AS sourceName,
       labels(source)[0] AS sourceType,
       source.jurisdiction AS sourceJurisdiction,
       target.id         AS targetId,
       target.name       AS targetName,
       labels(target)[0] AS targetType,
       target.jurisdiction AS targetJurisdiction,
       rel.percentage    AS percentage
LIMIT $edge_limit
"""


# --------------------------------------------------------------------------
# Dataset overview
# --------------------------------------------------------------------------

# OPTIONAL MATCH throughout: a plain MATCH that finds nothing collapses the row
# and the whole statement returns empty. On an unseeded database this query must
# still answer, with zeros.
DATASET_STATS = """
OPTIONAL MATCH (c:Company)
WITH count(c) AS companies
OPTIONAL MATCH (p:Person)
WITH companies, count(p) AS people
OPTIONAL MATCH ()-[o:OWNS]->()
WITH companies, people, count(o) AS ownershipEdges
OPTIONAL MATCH (:Person)-[f:OFFICER_OF]->(:Company)
WITH companies, people, ownershipEdges, count(f) AS officerships
OPTIONAL MATCH (e)-[:SANCTIONED_BY]->(:SanctionsProgram)
RETURN companies, people, ownershipEdges, officerships,
       count(DISTINCT e) AS sanctionedEntities
"""
