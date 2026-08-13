import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import { useAsync } from "../lib/useAsync";
import { flag, formatDate, percent } from "../lib/format";
import { PepBadge, SanctionBadge } from "../components/Badge";
import { EmptyState, ErrorState, LoadingRows, Skeleton } from "../components/States";

export function Person() {
  const { personId = "" } = useParams();
  const profile = useAsync((signal) => api.person(personId, signal), [personId]);

  if (profile.status === "loading") {
    return (
      <div className="card p-5">
        <Skeleton className="h-7 w-64" />
        <LoadingRows className="mt-6" />
      </div>
    );
  }

  if (profile.status === "error") {
    return (
      <div className="card">
        <ErrorState error={profile.error} onRetry={profile.reload} />
      </div>
    );
  }

  const person = profile.data;

  return (
    <div className="space-y-5">
      <header className="card p-5">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">{person.name}</h1>
          {person.sanctions.length > 0 && <SanctionBadge />}
          {person.is_pep && <PepBadge />}
        </div>
        <p className="mt-1.5 text-sm text-slate-500">
          {flag(person.nationality)} {person.nationality ?? "—"}
          {person.birth_year && <> · Born {person.birth_year}</>}
        </p>
        {person.address?.line && (
          <p className="mt-0.5 text-sm text-slate-500">
            {person.address.line}, {person.address.city}
          </p>
        )}
      </header>

      {person.sanctions.length > 0 && (
        <section className="rounded-lg border border-red-200 bg-red-50 p-5">
          <h2 className="text-sm font-semibold text-red-900">Sanctions listings</h2>
          <ul className="mt-2 space-y-1.5">
            {person.sanctions.map((entry, index) => (
              <li key={index} className="text-sm text-red-800">
                <span className="font-medium">{entry.program}</span>
                {entry.authority && <span className="text-red-700"> · {entry.authority}</span>}
                {entry.listed_on && (
                  <span className="text-red-600"> · listed {formatDate(entry.listed_on)}</span>
                )}
                {entry.reference && (
                  <span className="ml-2 font-mono text-xs text-red-600">{entry.reference}</span>
                )}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-red-700/80">
            This is fabricated demonstration data and does not reflect any real listing.
          </p>
        </section>
      )}

      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Direct shareholdings</h2>
          <span className="text-xs text-slate-500">
            Companies this individual holds shares in directly
          </span>
        </div>
        {person.holdings.length === 0 ? (
          <EmptyState
            title="No direct shareholdings"
            detail="This individual holds no companies directly. They may still hold interests through intermediaries."
          />
        ) : (
          <ul className="divide-y divide-slate-100">
            {person.holdings.map((holding) => (
              <li key={holding.id} className="flex items-center gap-3 px-5 py-2.5">
                <span className="tnum w-16 shrink-0 text-right text-sm font-semibold text-slate-900">
                  {percent(holding.percentage)}
                </span>
                <Link
                  to={`/company/${encodeURIComponent(holding.id)}`}
                  className="min-w-0 flex-1 truncate text-sm text-slate-900 underline-offset-2
                             hover:underline"
                >
                  {holding.name}
                </Link>
                <span className="shrink-0 text-xs text-slate-500">
                  {flag(holding.jurisdiction)} {holding.jurisdiction ?? ""}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
