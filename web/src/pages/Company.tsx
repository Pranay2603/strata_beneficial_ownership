import { lazy, Suspense, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import { useAsync } from "../lib/useAsync";
import { flag, formatDate, percent } from "../lib/format";
import { Badge, PepBadge, SanctionBadge } from "../components/Badge";

// Cytoscape and dagre are the bulk of the bundle and are only needed on this
// page, so they load on demand rather than on first paint.
const GraphCanvas = lazy(() =>
  import("../components/GraphCanvas").then((module) => ({ default: module.GraphCanvas })),
);
import { AttributionBar, OwnersTable } from "../components/OwnersTable";
import { OpacityPanel, RiskSignals, RiskVerdict } from "../components/RiskPanel";
import { EmptyState, ErrorState, LoadingRows, Skeleton } from "../components/States";

const DEPTH_OPTIONS = [2, 3, 4, 5, 6];

export function Company() {
  const { companyId = "" } = useParams();
  const [depth, setDepth] = useState(6);
  const [tracedPath, setTracedPath] = useState<string[] | null>(null);

  // Four independent requests rather than one aggregate: each panel shows its
  // own loading state and a slow traversal never blocks the header from
  // rendering.
  const profile = useAsync((signal) => api.company(companyId, signal), [companyId]);
  const owners = useAsync(
    (signal) => api.beneficialOwners(companyId, { maxDepth: depth }, signal),
    [companyId, depth],
  );
  const risk = useAsync((signal) => api.risk(companyId, depth, signal), [companyId, depth]);
  const graph = useAsync((signal) => api.graph(companyId, depth, signal), [companyId, depth]);

  if (profile.status === "error") {
    return (
      <div className="card">
        <ErrorState error={profile.error} onRetry={profile.reload} />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {profile.status === "loading" ? (
        <div className="card p-5">
          <Skeleton className="h-7 w-72" />
          <Skeleton className="mt-3 h-4 w-96" />
        </div>
      ) : (
        <CompanyHeader
          profile={profile.data}
          depth={depth}
          onDepthChange={setDepth}
        />
      )}

      {risk.status === "loading" && <Skeleton className="h-44 rounded-lg" />}
      {risk.status === "error" && (
        <div className="card">
          <ErrorState error={risk.error} onRetry={risk.reload} />
        </div>
      )}
      {risk.status === "success" && <RiskVerdict risk={risk.data} />}

      <div className="grid gap-5 lg:grid-cols-5">
        <section className="card overflow-hidden lg:col-span-3">
          <div className="card-header">
            <h2 className="card-title">Ownership structure</h2>
            <span className="text-xs text-slate-500">
              Click a node to open it · hover to isolate
            </span>
          </div>
          <div className="h-[26rem] bg-slate-50/60">
            {graph.status === "loading" && (
              <div className="flex h-full items-center justify-center">
                <div className="w-64 space-y-3">
                  <Skeleton className="mx-auto h-10 w-40" />
                  <Skeleton className="mx-auto h-10 w-52" />
                  <Skeleton className="mx-auto h-10 w-44" />
                </div>
              </div>
            )}
            {graph.status === "error" && (
              <ErrorState error={graph.error} onRetry={graph.reload} />
            )}
            {graph.status === "success" &&
              (graph.data.edges.length === 0 ? (
                <EmptyState
                  title="No recorded shareholders"
                  detail="This company has no ownership relationships in the registry."
                />
              ) : (
                <Suspense fallback={<GraphSkeleton />}>
                  <GraphCanvas graph={graph.data} highlightPath={tracedPath} className="h-full" />
                </Suspense>
              ))}
          </div>
        </section>

        <section className="card lg:col-span-2">
          <div className="card-header">
            <h2 className="card-title">Beneficial owners</h2>
            {owners.status === "success" && (
              <span className="text-xs text-slate-500">
                at or above {percent(owners.data.threshold, 0)}
              </span>
            )}
          </div>

          {owners.status === "loading" && <LoadingRows className="px-5 py-4" />}
          {owners.status === "error" && (
            <ErrorState error={owners.error} onRetry={owners.reload} />
          )}
          {owners.status === "success" && (
            <>
              <div className="border-b border-slate-100">
                <AttributionBar result={owners.data} />
              </div>
              <OwnersTable result={owners.data} onHoverPath={setTracedPath} />
            </>
          )}
        </section>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        {risk.status === "success" && <RiskSignals risk={risk.data} />}
        {risk.status === "success" && <OpacityPanel risk={risk.data} />}
      </div>

      {profile.status === "success" && <RegistryDetail profile={profile.data} />}
    </div>
  );
}

function GraphSkeleton() {
  return (
    <div className="flex h-full items-center justify-center">
      <div className="w-64 space-y-3">
        <Skeleton className="mx-auto h-10 w-40" />
        <Skeleton className="mx-auto h-10 w-52" />
        <Skeleton className="mx-auto h-10 w-44" />
      </div>
    </div>
  );
}

function CompanyHeader({
  profile,
  depth,
  onDepthChange,
}: {
  profile: import("../api/types").CompanyProfile;
  depth: number;
  onDepthChange: (value: number) => void;
}) {
  return (
    <header className="card p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              {profile.name}
            </h1>
            {profile.sanctions.length > 0 && <SanctionBadge />}
            {profile.status && (
              <Badge tone={profile.status === "Active" ? "neutral" : "medium"}>
                {profile.status}
              </Badge>
            )}
          </div>
          <p className="mt-1.5 text-sm text-slate-500">
            {flag(profile.jurisdiction_code)} {profile.jurisdiction_name ?? "—"}
            {profile.registry_id && <> · Registry {profile.registry_id}</>}
            {profile.incorporated_on && <> · Incorporated {formatDate(profile.incorporated_on)}</>}
          </p>
          {profile.address?.line && (
            <p className="mt-0.5 text-sm text-slate-500">
              {profile.address.line}, {profile.address.city}
            </p>
          )}
        </div>

        <label className="flex shrink-0 items-center gap-2 text-xs text-slate-600">
          Traversal depth
          <select
            value={depth}
            onChange={(event) => onDepthChange(Number(event.target.value))}
            className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm
                       text-slate-900 focus:border-slate-400 focus:outline-none"
          >
            {DEPTH_OPTIONS.map((value) => (
              <option key={value} value={value}>
                {value} hops
              </option>
            ))}
          </select>
        </label>
      </div>
    </header>
  );
}

function RegistryDetail({ profile }: { profile: import("../api/types").CompanyProfile }) {
  return (
    <div className="grid gap-5 lg:grid-cols-3">
      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Direct shareholders</h2>
        </div>
        {profile.direct_owners.length === 0 ? (
          <EmptyState title="No direct shareholders recorded" />
        ) : (
          <ul className="divide-y divide-slate-100">
            {profile.direct_owners.map((owner) => (
              <li key={owner.id} className="flex items-center gap-3 px-5 py-2.5">
                <span className="tnum w-14 shrink-0 text-right text-sm font-semibold text-slate-900">
                  {percent(owner.percentage)}
                </span>
                <Link
                  to={
                    owner.type === "Company"
                      ? `/company/${encodeURIComponent(owner.id)}`
                      : `/person/${encodeURIComponent(owner.id)}`
                  }
                  className="min-w-0 flex-1 truncate text-sm text-slate-900 underline-offset-2
                             hover:underline"
                >
                  {owner.name}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Officers</h2>
        </div>
        {profile.officers.length === 0 ? (
          <EmptyState title="No officers recorded" />
        ) : (
          <ul className="divide-y divide-slate-100">
            {profile.officers.map((person) => (
              <li key={`${person.id}-${person.role}`} className="px-5 py-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/person/${encodeURIComponent(person.id)}`}
                    className="text-sm text-slate-900 underline-offset-2 hover:underline"
                  >
                    {person.name}
                  </Link>
                  {person.is_pep && <PepBadge />}
                </div>
                <p className="text-xs text-slate-500">
                  {person.role}
                  {person.appointed_on && ` · appointed ${formatDate(person.appointed_on)}`}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Holdings in other companies</h2>
        </div>
        {profile.holdings.length === 0 ? (
          <EmptyState title="Holds no other companies" />
        ) : (
          <ul className="divide-y divide-slate-100">
            {profile.holdings.map((holding) => (
              <li key={holding.id} className="flex items-center gap-3 px-5 py-2.5">
                <span className="tnum w-14 shrink-0 text-right text-sm font-semibold text-slate-900">
                  {percent(holding.percentage)}
                </span>
                <Link
                  to={`/company/${encodeURIComponent(holding.id)}`}
                  className="min-w-0 flex-1 truncate text-sm text-slate-900 underline-offset-2
                             hover:underline"
                >
                  {holding.name}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
