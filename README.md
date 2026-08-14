# Strata — Beneficial Ownership Explorer

Trace who ultimately owns and controls a company through layered corporate structures, and
screen the result against sanctions and politically exposed persons.

Built on **CognoDB** (openCypher over Bolt), a **FastAPI** backend and a **React + TypeScript**
frontend, deployed as a single container.

### ▶ [Live demo — strata-tsg6.onrender.com](https://strata-tsg6.onrender.com)

Start with **Halcyon Freight Ltd** on the landing page: 66% sanctioned ownership, blocked under
OFAC's 50% rule, from two shareholders neither of whom reaches 50% alone.

*Hosted on a free instance that idles after inactivity — the first request after a quiet period
takes ~30 seconds while the container wakes. Everything after that is immediate.*

> **All data in this application is synthetic.** Company names, individuals, sanctions listings
> and PEP designations are fictional and generated for demonstration. Nothing here refers to a
> real person or entity, and every sanctions reference is tagged `FICTIONAL-`.

---

## Contents

- [The problem](#the-problem)
- [Why a graph database?](#why-a-graph-database)
- [Data model](#data-model)
- [The main queries](#the-main-queries)
- [The 50% rule, and why it is not a `SUM`](#the-50-rule-and-why-it-is-not-a-sum)
- [Screenshots](#screenshots)
- [Running it](#running-it)
- [Architecture](#architecture)
- [Tests](#tests)
- [Deployment](#deployment)
- [What I would do with more time](#what-i-would-do-with-more-time)

---

## The problem

A compliance analyst onboarding a corporate client has to answer one question before approving
it: **who is actually behind this company, and is any of them sanctioned?**

That question is hard because ownership is layered, cross-border, and frequently structured to
be hard to follow. Two rules make it a computation over *paths* rather than a lookup:

- **The 25% beneficial-owner threshold** (FATF, EU AMLD, FinCEN's Corporate Transparency Act)
  requires identifying natural persons whose *effective* ownership reaches 25%. Effective
  ownership is the product of the percentages along each chain, summed across every distinct
  chain that reaches the same person.
- **OFAC's 50% rule** blocks an entity when sanctioned parties own 50% or more **in aggregate,
  directly or indirectly** — even when the entity itself appears on no list.

The second is, quite literally, a graph aggregation rule written into law.

**Target user:** a KYC / compliance analyst. Secondary: procurement officers screening bidders,
and investigative journalists.

**Workflow:** search a company → review its registered shareholders → resolve beneficial owners
with the chains that produce each figure → read the sanctions verdict → inspect the structure
visually → optionally compare two companies for shared control.

---

## Why a graph database?

The interesting questions here are all about the *shape and length of a path*, not about rows.

**1. The answer is a path, not a value.** An analyst cannot act on "Eleanor Vance holds 100%".
They need *how*: 15% directly, 33% through Brookfield, 30% through Caldera, 22% through
Brookfield into Caldera. In Cypher the path is the result — `nodes(path)` and
`relationships(path)` hand it straight back. In SQL a recursive CTE can compute the number, but
reconstructing the individual chains that produced it means carrying an array of visited nodes
through every iteration and unpacking it afterwards.

**2. Weights compound along the path and reconverge.** Effective ownership is a *product* down
each branch and a *sum* where branches meet on the same person. A recursive CTE can do this, but
the moment ownership diamonds appear — the same person reachable by four routes — the query has
to multiply along each branch, deduplicate the branches, and re-aggregate per endpoint. That is
a page of SQL for what is six lines of Cypher.

**3. Depth is unknown and cycles are real.** Chains are 1 to 6 hops here and unbounded in the
real world, and companies genuinely do own themselves through intermediaries. Cypher's
relationship-uniqueness rule terminates a cyclic traversal for free; `MATCH cycle =
(c:Company)-[:OWNS*2..6]->(c)` finds circular shareholding in one line. The SQL equivalent is a
recursive CTE carrying a visited-set array purely to avoid looping forever.

**4. Different edge types traverse identically.** "Who controls both of these companies?" spans
`OWNS` and `OFFICER_OF` — shareholding and directorship are both control. Cypher expresses that
as `[:OWNS|OFFICER_OF*1..4]`. Relationally they are separate tables, so "any control path up to
four hops" becomes a UNION over every combination of hop count and edge type at each position.

**Where SQL would be fine, and I want to be honest about it:** the company profile page — name,
jurisdiction, direct shareholders, officers — is a handful of joins and a relational schema
would serve it perfectly well. The graph earns its place on the traversals, not on the CRUD.

---

## Data model

```mermaid
flowchart LR
    P(["Person"])
    C["Company"]
    J["Jurisdiction"]
    S["SanctionsProgram"]
    A["Address"]

    P -- "OWNS<br/>percentage, since, source" --> C
    C -- "OWNS<br/>percentage, since, source" --> C
    P -- "OFFICER_OF<br/>role, appointedOn" --> C
    C -- "INCORPORATED_IN" --> J
    P -- "SANCTIONED_BY<br/>listedOn, programRef" --> S
    C -- "SANCTIONED_BY<br/>listedOn, programRef" --> S
    C -- "REGISTERED_AT" --> A
    P -- "REGISTERED_AT" --> A
```

### Nodes

| Label | Properties |
| --- | --- |
| `Company` | `id`, `name`, `nameLower`, `jurisdiction`, `incorporatedOn`, `status`, `registryId` |
| `Person` | `id`, `name`, `nameLower`, `nationality`, `birthYear`, `isPEP` |
| `Jurisdiction` | `code`, `name`, `secrecyScore` |
| `SanctionsProgram` | `id`, `name`, `authority` |
| `Address` | `id`, `line`, `city`, `countryCode` |

### Relationships, and why each exists

| Relationship | Properties | Why it is modelled this way |
| --- | --- | --- |
| `(Company\|Person)-[:OWNS]->(Company)` | `percentage`, `since`, `source` | The weighted core edge. The **source may be either a person or a company**, and the traversal does not care — that heterogeneity is exactly what a relational schema handles badly. |
| `(Person)-[:OFFICER_OF]->(Company)` | `role`, `appointedOn` | **Control without ownership.** A director holding 0% can still control an entity. Modelling it as a separate edge type lets one pattern traverse both kinds of control. |
| `(Company)-[:INCORPORATED_IN]->(Jurisdiction)` | — | Secrecy scoring lives on the `Jurisdiction` node, so "how opaque is this structure" is answered by walking the graph rather than filtering a string column. |
| `(Company\|Person)-[:SANCTIONED_BY]->(SanctionsProgram)` | `listedOn`, `programRef` | A node rather than a boolean flag, so one listing is shared by every party on it and the programme's own attributes live in one place. |
| `(Company\|Person)-[:REGISTERED_AT]->(Address)` | — | Two nominally unrelated companies sharing a registered office is a routine red flag, and it is a **different traversal shape**: two hops through a shared node rather than a descent down a chain. |

Five relationship types, each answering a question. There is deliberately no generic
`RELATED_TO` edge to make the visualisation look busier.

### Constraints and indexes

```cypher
CREATE CONSTRAINT company_id_unique IF NOT EXISTS FOR (c:Company) REQUIRE c.id IS UNIQUE;
CREATE CONSTRAINT person_id_unique  IF NOT EXISTS FOR (p:Person)  REQUIRE p.id IS UNIQUE;
-- also Jurisdiction.code, SanctionsProgram.id, Address.id

CREATE INDEX company_name_lower IF NOT EXISTS FOR (c:Company) ON (c.nameLower);
CREATE INDEX person_name_lower  IF NOT EXISTS FOR (p:Person)  ON (p.nameLower);
```

`nameLower` is a denormalised lowercase copy of `name`. Case-insensitive matching on `name`
itself could not use an index at all.

### Dataset

**1,115 companies, 489 individuals and roughly 5,300 relationships** — the scale the free c0
instance is sized for. The live *Registry contents* panel reports these same counts straight from
the database, so the figures here and in the running app agree. Built in two parts by
`scripts/dataset.py`:

- **Curated scenarios**, hand-authored so each query has a deliberate, reproducible case: a
  diamond that reconverges, a sanctions aggregate that crosses 50%, one that lands at 48.98%,
  a genuine ownership cycle, a chain that dead-ends in nominees.
- **A generated background population** from a fixed seed, so a reseed reproduces it exactly.

---

## The main queries

All queries live in [`app/graph/queries.py`](app/graph/queries.py), and the running application
serves them at `/api/queries` — the *Insights* page renders the real statements, read from the
same constants the requests execute, so what is displayed cannot drift from what ran.

### 1. Effective beneficial ownership — the multi-hop traversal

```cypher
MATCH path = (owner:Person)-[:OWNS*1..6]->(target:Company {id: $company_id})
WHERE length(path) <= $max_depth
WITH owner, path,
     reduce(share = 1.0, r IN relationships(path) | share * r.percentage / 100.0) AS pathShare
ORDER BY pathShare DESC
WITH owner,
     sum(pathShare) * 100.0 AS effectivePercentage,
     count(path) AS pathCount,
     collect({ percentage: pathShare * 100.0,
               hops:     [n IN nodes(path) | n.id],
               hopNames: [n IN nodes(path) | n.name],
               edges:    [r IN relationships(path) | r.percentage] })[0..$max_paths_per_owner]
       AS contributingPaths
RETURN owner.id AS id, owner.name AS name, effectivePercentage, pathCount, contributingPaths
ORDER BY effectivePercentage DESC
```

`reduce` computes the product along each chain; `sum` aggregates the chains that reconverge on
the same person. **Try it on Meridian Logistics** — four chains, none above 33%, totalling 100%.

### 2. Circular shareholding — one line, and awkward in SQL

```cypher
MATCH cycle = (c:Company)-[:OWNS*2..6]->(c)
RETURN c.name, length(cycle) AS hops, [n IN nodes(cycle) | n.name] AS memberNames
LIMIT $limit
```

### 3. Shared control — two edge types, one pattern

```cypher
MATCH pathA = (p:Person)-[:OWNS|OFFICER_OF*1..4]->(a:Company {id: $company_a})
MATCH pathB = (p)-[:OWNS|OFFICER_OF*1..4]->(b:Company {id: $company_b})
RETURN p.name, min(length(pathA) + length(pathB)) AS closestDistance
```

**Try it on Bramble & Co vs Thistle Retail** — the same person controls both, by shareholding
on one side and a directorship on the other.

### 4. Ownership routed through secrecy jurisdictions

```cypher
MATCH path = (owner:Person)-[:OWNS*1..6]->(target:Company {id: $company_id})
WHERE length(path) <= $max_depth
UNWIND nodes(path) AS hop
MATCH (hop)-[:INCORPORATED_IN]->(j:Jurisdiction)
WHERE j.secrecyScore >= $min_secrecy_score
RETURN DISTINCT hop.name, j.name, j.secrecyScore
ORDER BY j.secrecyScore DESC
```

### A note on parameterisation

Every statement is a module-level constant with `$`-parameters. Nothing is built by string
concatenation, so no input can alter query structure.

**Traversal depth is the one interesting case.** Cypher does not permit a parameter inside
variable-length bounds — `[:OWNS*1..$depth]` is a syntax error. The usual workaround is to
interpolate the number into the query text, which reintroduces exactly the string-building this
codebase avoids. Instead the pattern is bounded by a **literal** ceiling of 6 and the caller's
depth is applied as `length(path) <= $max_depth`. The statements stay constant, and the
traversal stays bounded — which matters on a 256 MB instance where an unbounded expansion is an
out-of-memory error.

---

## The 50% rule, and why it is not a `SUM`

This is the part worth reading.

OFAC aggregates the holdings of blocked parties. The trap is **double counting when one blocked
party sits above another**. Take Halcyon Freight:

- `Tiberius Holdings` (**sanctioned**) holds **45%** of Halcyon directly.
- `Dmitri Arsov` (**sanctioned**) wholly owns Tiberius.
- Arsov also holds 60% of `Selene Maritime` (not sanctioned), which holds 35% of Halcyon.

Summing every sanctioned party on every chain gives **45 + 45 + 21 = 111%** — a nonsense figure.
Arsov's holding *through Tiberius* is the same 45% Tiberius already accounts for.

The rule applied here: **count a chain only when its origin is sanctioned and no intermediate
node on that chain is sanctioned.** That keeps exactly the blocked party nearest the target on
every route — the frontier — so each slice of ownership is attributed once:

| Chain | Share | Counted? |
| --- | --- | --- |
| Tiberius → Halcyon | 45% | ✅ origin sanctioned, no sanctioned intermediate |
| Arsov → Tiberius → Halcyon | 45% | ❌ Tiberius is sanctioned and already counted |
| Arsov → Selene → Halcyon | 21% | ✅ Selene is not sanctioned |
| Selene → Halcyon, Thorne → … | — | ❌ origin not sanctioned |

**Total: 66% → blocked.**

This logic lives in [`app/graph/risk.py`](app/graph/risk.py) as a pure function over plain data,
**not** in Cypher. That is a deliberate split: the database does the traversal, which is what it
is good at, and the rule lives where it can be unit tested without a database. Expressing the
"no sanctioned intermediate" condition as a predicate nested inside a path pattern produces
Cypher that nobody can review and nothing can test.
[`tests/test_sanctions_rule.py`](tests/test_sanctions_rule.py) asserts both the correct 66% and
that naive summation gives 111%.

---

## Screenshots

**Halcyon Freight — blocked at 66% under the 50% rule.** The verdict, the parties behind it, the
structure, and the individual chains that produce each figure.

![Company page with a blocked verdict](docs/screenshots/02-company-blocked.png)

| | |
| --- | --- |
| ![Landing page](docs/screenshots/01-home.png) | ![Ownership graph](docs/screenshots/03-graph.png) |
| *Curated entry points, so the first click lands on something meaningful* | *Meridian — one owner reached by four chains, laid out top-down* |
| ![Query catalogue](docs/screenshots/04-queries.png) | ![Opaque structure](docs/screenshots/06-opaque.png) |
| *The real Cypher, read from the source rather than copied* | *Vantage Point — 70% of ownership cannot be attributed to a person* |
| ![Shared control](docs/screenshots/05-compare.png) | ![Database unreachable](docs/screenshots/07-database-down.png) |
| *One person controlling two companies by different means* | *The degraded state — an explicit screen, not a stack trace* |

---

## Running it

### Prerequisites

Python 3.11+, Node 20+.

### 1. Create a CognoDB instance

1. Sign up at **<https://console.cognodb.com/signup>** — the free tier needs no card.
2. Create a free **c0** instance and pick a region. It provisions in about a minute.
3. Copy the connection URI (`bolt+s://<instance-id>.databases.cognodb.com`) and the generated
   password for user `cognodb`. **The password is shown exactly once** — save it immediately.

> The assignment brief gives the host as `…databases.cognodb.cloud`. That domain does not
> resolve; instances are issued on **`…databases.cognodb.com`**. Use whatever the console shows.

### 2. Configure

```bash
cp .env.example .env
# edit .env and fill in COGNODB_URI and COGNODB_PASSWORD
```

`.env` is gitignored. Nothing reads a credential from anywhere else, and the process refuses to
start if either value is missing or still a placeholder.

### 3. Install and seed

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m scripts.seed             # applies constraints/indexes, then loads
```

Useful flags: `--groups 40` for a smaller dataset, `--keep` to upsert without wiping first.

### 4. Run

Two processes in development, so the frontend hot-reloads:

```bash
uvicorn app.main:app --reload --port 8000      # terminal 1
cd web && npm install && npm run dev           # terminal 2  ->  http://localhost:5173
```

Vite proxies `/api` to port 8000, so the frontend uses the same relative URLs in development as
in production.

**Or run it exactly as deployed**, one container serving both:

```bash
docker build -t strata .
docker run --rm -p 8000:8000 --env-file .env strata     # -> http://localhost:8000
```

API documentation is at `/api/docs`.

---

## Architecture

```
app/
  config.py           Environment-sourced settings; fails fast on missing secrets
  errors.py           Typed errors with a stable HTTP + JSON representation
  scenarios.py        Curated demo entry points
  db/driver.py        One AsyncDriver per process; timeouts, circuit breaker, lifecycle
  graph/
    queries.py        Every Cypher statement, parameterised, in one place
    ownership.py      Effective ownership and the graph view
    risk.py           The 50% rule, PEP aggregation, signal construction
    entities.py       Search, profiles, batched risk flags
    analysis.py       Shared control, shared addresses, cycles
    mappers.py        Driver-native types -> JSON-safe primitives
  api/                Routers, request validation, dependencies
  schemas/            Response models
scripts/
  dataset.py          Synthetic registry construction (curated + generated)
  schema.py           Constraints and indexes
  seed.py             Batched, idempotent loader
web/src/
  api/                Typed client; ApiError carries the code the UI branches on
  components/         Graph canvas, risk panels, owner table, state views
  pages/              Home, Company, Person, Compare, Insights
tests/                Sanctions rule and dataset integrity, no database required
```

### Decisions worth defending

**One driver per process.** The `AsyncDriver` owns a connection pool and is shared across
requests. A driver per request would pay a TLS handshake every time and exhaust the free tier's
connection budget. This is also why the app is **not** deployed as serverless functions — cold
starts opening fresh Bolt sessions against a 0.5 vCPU instance is the most likely way a demo
dies.

**The app starts even when the database is down.** A failed connectivity probe at startup is
logged, not fatal. `/api/health` reports the degradation, data routes return a structured 503,
and the UI renders a dedicated "database unreachable" screen with a retry. A container that
refuses to boot because a dependency is down fails its platform health check and gets
restart-looped, which is strictly worse. `/api/health/live` exists separately for exactly that
reason — it is the endpoint Render checks.

**A circuit breaker in front of the driver.** The Neo4j driver retries with exponential backoff,
so with the database down a single query spends several seconds failing, and a page issuing four
requests would take half a minute to show its error state. After one failure, further queries
fail immediately for five seconds. Measured: **9,000 ms → 2 ms**.

**Client-side query deadlines.** Timeouts are enforced with `asyncio.wait_for` rather than Cypher
transaction timeouts. CognoDB is not Neo4j and need not honour server-side transaction timeout
semantics identically; a client-side deadline is a guarantee we control.

**A layered graph layout, not a force simulation.** Ownership is a hierarchy — ultimate owners
belong at the top, the company under examination at the bottom, and vertical position should
mean something. A force-directed layout renders the same data as an undifferentiated cloud and
throws that information away. Edge thickness encodes the size of each holding.

**The driver pinned to `neo4j>=5.24,<6.0`.** CognoDB speaks Bolt 5.0–5.4; the 5.x driver
negotiates Bolt 5.x. A 6.x driver may negotiate a protocol version the server does not
implement.

**No `apoc.*` or `gds.*`.** CognoDB's documentation states that graph algorithms such as PageRank
are not shipped. Every computation here is plain openCypher plus application code, so nothing
depends on a plugin ecosystem that is not there.

### Two things CognoDB does differently from Neo4j

Both were found by running against the real instance, and both changed the code.

**1. Variable-length paths enforce node uniqueness, not relationship uniqueness.**

Neo4j allows a node to repeat within a variable-length path, which is what makes the textbook
cycle query work. CognoDB does not: a traversal never returns to a node already on the path.
Verified directly against the seeded cycle — from Orpheus, `[:OWNS*2]` returns a path and
`[:OWNS*3]`, which would close the loop, returns nothing.

The consequence is that this matches **nothing at all** on CognoDB:

```cypher
MATCH cycle = (c:Company)-[:OWNS*2..6]->(c)   -- works on Neo4j, empty on CognoDB
```

So cycles are found in two pieces — an open chain of distinct nodes, then the single closing
edge back to the origin:

```cypher
MATCH chain = (c:Company)-[:OWNS*1..5]->(last:Company)
MATCH (last)-[:OWNS]->(c)
```

This is portable: it means the same thing on both engines. The stricter rule is also a quiet
benefit for the ownership arithmetic — a share routed through a cycle cannot be counted twice on
different rotations of the same loop. `tests/conftest.py` models node uniqueness so the test
suite predicts the engine the application actually runs against.

**2. `driver.execute_query` costs twice the round trip of an auto-commit `session.run`.**

It wraps the statement in a managed transaction, paying a BEGIN and a COMMIT on top of the query.
Measured against the instance: **518 ms versus 258 ms** for the same lookup — exactly one extra
round trip. Since every statement here is a single self-contained read, the driver uses
auto-commit and supplies its own bounded retry, which is the only thing given up.

### On latency

Query *execution* is not the cost. `RETURN 1` takes **501 ms** against the instance used in
development, while the six-hop weighted traversal takes **524 ms** — about 23 ms of actual work
on top of the round trip. Performance here is almost entirely a function of round-trip count and
instance region, which is why requests are batched (`fetch_risk_flags` decorates a whole result
set in one call) and issued concurrently, and why the frontend fires its four requests in
parallel rather than in sequence.

**If the application feels slow, check the region before the queries.** Co-locating the service
with the database took the round trip from 250 ms to **~75 ms** in this deployment — worth more
than any query tuning in this repository. See [Deployment](#deployment) for the measurements.

---

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

19 tests, no database required. They cover the sanctions frontier rule (including the 111%
double-counting case it prevents), the 48.98% near-miss boundary, the reconverging diamond,
referential integrity of the seed data, and determinism of generation.

---

## Deployment

Deployed as a **single container** — FastAPI serves the built frontend from `web/dist` — so
there is one origin, no CORS configuration in production, one URL and one set of environment
variables.

Running at **<https://strata-tsg6.onrender.com>**.

On [Render](https://render.com): **New → Blueprint**, point it at this repository. `render.yaml`
declares the service; `COGNODB_URI` and `COGNODB_PASSWORD` are marked `sync: false`, so Render
prompts for them and stores them in its own environment — they are never committed.

### Why the service is pinned to `us-west`

Every endpoint costs one or two Bolt round trips, and at this dataset size the queries themselves
are effectively free — response time is almost entirely network. So the distance between the
*service* and the *database* is the only latency lever that matters, and it is worth spending the
one line in `render.yaml` to control it:

| Hop | Round trip |
| --- | --- |
| Laptop in India → CognoDB | ~250 ms |
| Render `us-west` → CognoDB | **~75 ms** |

Co-locating the container with the database cut the database hop roughly threefold. Moving the
*database* closer to the developer would have optimised the wrong hop — it would have made the
hosted demo slower, not faster, because in production no request originates from the laptop.

The remaining latency a visitor sees is their own distance to Oregon, which no amount of tuning
from here can change. Pages issue their queries concurrently, so a company view costs one round
trip's wait rather than four.

> The free tier idles after inactivity, so the **first request after a quiet period takes ~30
> seconds** to wake the container.

Keep the CognoDB instance running while the submission is under review.

---

## What I would do with more time

- **Temporal ownership.** Real registries are as-of-date; `since` is stored but not queried.
  "Who owned this on the day of the transaction?" is the natural next question and roughly
  doubles the model's complexity.
- **Entity resolution.** "Tiberius Holdings Ltd" and "Tiberius Hldgs Limited" are the same
  company. Doing this properly is a project on its own.
- **Full-text search.** Name search uses `CONTAINS` against an indexed `nameLower`, which does
  not seek — it scans. Fine at a few thousand nodes, wrong at a few million; the fix is a
  full-text index.
- **Cache the traversal.** Ownership changes rarely and the same companies get looked at
  repeatedly. A short TTL cache in front of the ownership queries would remove most of the load.
- **Code-split the graph canvas.** Cytoscape is the bulk of a 264 KB gzipped bundle and is only
  needed on views that draw a graph.
