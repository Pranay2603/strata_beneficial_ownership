import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useAsync } from "../lib/useAsync";
import { closedChain } from "../lib/format";
import { EmptyState, ErrorState, LoadingRows } from "../components/States";

export function Insights() {
  const cycles = useAsync((signal) => api.cycles(signal), []);
  const addresses = useAsync((signal) => api.sharedAddresses(signal), []);

  return (
    <div className="space-y-5">
      <header>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Registry-wide patterns
        </h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-600">
          Structures that only become visible when you look across the whole registry rather
          than at one company at a time.
        </p>
      </header>

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="card">
          <div className="card-header">
            <h2 className="card-title">Circular shareholding</h2>
            <span className="text-xs text-slate-500">companies that own themselves</span>
          </div>

          {cycles.status === "loading" && <LoadingRows className="px-5 py-4" rows={3} />}
          {cycles.status === "error" && (
            <ErrorState error={cycles.error} onRetry={cycles.reload} />
          )}
          {cycles.status === "success" &&
            (cycles.data.length === 0 ? (
              <EmptyState
                title="No circular structures"
                detail="No company in the registry ultimately owns itself."
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {cycles.data.map((cycle) => (
                  <li key={cycle.member_ids.join("-")} className="px-5 py-3">
                    <div className="flex items-baseline gap-2">
                      <span className="tnum shrink-0 text-xs font-semibold text-slate-400">
                        {cycle.hops} hops
                      </span>
                      <p className="text-sm text-slate-700">
                        {closedChain(cycle.member_names)}
                      </p>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1">
                      {cycle.member_ids.map((id, index) => (
                        <Link
                          key={id}
                          to={`/company/${encodeURIComponent(id)}`}
                          className="text-xs text-slate-500 underline-offset-2 hover:underline"
                        >
                          {cycle.member_names[index]}
                        </Link>
                      ))}
                    </div>
                  </li>
                ))}
              </ul>
            ))}
        </section>

        <section className="card">
          <div className="card-header">
            <h2 className="card-title">Shared registered offices</h2>
            <span className="text-xs text-slate-500">one address, many companies</span>
          </div>

          {addresses.status === "loading" && <LoadingRows className="px-5 py-4" rows={3} />}
          {addresses.status === "error" && (
            <ErrorState error={addresses.error} onRetry={addresses.reload} />
          )}
          {addresses.status === "success" &&
            (addresses.data.length === 0 ? (
              <EmptyState title="No shared addresses" />
            ) : (
              <ul className="divide-y divide-slate-100">
                {addresses.data.map((address) => (
                  <li key={address.address_id} className="px-5 py-3">
                    <div className="flex items-baseline justify-between gap-3">
                      <p className="text-sm font-medium text-slate-900">{address.line}</p>
                      <span className="tnum shrink-0 text-xs text-slate-500">
                        {address.occupant_count} companies
                      </span>
                    </div>
                    <p className="text-xs text-slate-500">
                      {address.city}, {address.country_code}
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1">
                      {address.occupants.slice(0, 6).map((occupant) => (
                        <Link
                          key={occupant.id}
                          to={`/company/${encodeURIComponent(occupant.id)}`}
                          className="text-xs text-slate-600 underline-offset-2 hover:underline"
                        >
                          {occupant.name}
                        </Link>
                      ))}
                      {address.occupants.length > 6 && (
                        <span className="text-xs text-slate-400">
                          +{address.occupants.length - 6} more
                        </span>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            ))}
        </section>
      </div>

      <QueryCatalogue />
    </div>
  );
}

/**
 * The Cypher behind the application, served from the same constants the
 * requests execute — so what is shown here is what actually ran.
 */
function QueryCatalogue() {
  const catalogue = useAsync((signal) => api.queries(signal), []);
  const [open, setOpen] = useState<string | null>(null);

  return (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">The queries behind this</h2>
        <span className="text-xs text-slate-500">read from the source, not copied</span>
      </div>

      {catalogue.status === "loading" && <LoadingRows className="px-5 py-4" rows={3} />}
      {catalogue.status === "error" && (
        <ErrorState error={catalogue.error} onRetry={catalogue.reload} />
      )}

      {catalogue.status === "success" && (
        <ul className="divide-y divide-slate-100">
          {catalogue.data.map((entry) => {
            const isOpen = open === entry.key;
            return (
              <li key={entry.key}>
                <button
                  type="button"
                  onClick={() => setOpen(isOpen ? null : entry.key)}
                  aria-expanded={isOpen}
                  className="flex w-full items-start justify-between gap-4 px-5 py-3.5 text-left
                             hover:bg-slate-50"
                >
                  <span className="min-w-0">
                    <span className="block text-sm font-medium text-slate-900">{entry.name}</span>
                    <span className="mt-0.5 block text-sm text-slate-600">{entry.purpose}</span>
                  </span>
                  <span className="shrink-0 pt-0.5 text-xs font-medium text-slate-500">
                    {isOpen ? "Hide" : "Cypher"}
                  </span>
                </button>

                {isOpen && (
                  <div className="border-t border-slate-100 bg-slate-50/70 px-5 py-4">
                    {entry.versus_sql && (
                      <p className="mb-3 border-l-2 border-slate-300 pl-3 text-sm text-slate-600">
                        <span className="font-medium text-slate-700">Relationally: </span>
                        {entry.versus_sql}
                      </p>
                    )}
                    <pre className="overflow-x-auto rounded-md bg-slate-900 p-4 text-xs
                                    leading-relaxed text-slate-100">
                      <code>{entry.cypher}</code>
                    </pre>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
