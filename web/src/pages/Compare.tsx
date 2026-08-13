import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { EntitySummary, SharedControlResponse } from "../api/types";
import { useAsync } from "../lib/useAsync";
import { PepBadge } from "../components/Badge";
import { SearchBox } from "../components/SearchBox";
import { EmptyState, ErrorState, LoadingRows } from "../components/States";

const SUGGESTION: [string, string] = ["c-bramble-co", "c-thistle-retail"];

/**
 * Two companies, one question: is the same person behind both?
 *
 * The traversal walks OWNS and OFFICER_OF interchangeably, so control by
 * shareholding and control by directorship are found by the same pattern.
 */
export function Compare() {
  const [a, setA] = useState<EntitySummary | null>(null);
  const [b, setB] = useState<EntitySummary | null>(null);

  const ready = a !== null && b !== null && a.id !== b.id;

  const result = useAsync(
    (signal) => (ready ? api.sharedControl(a.id, b.id, signal) : Promise.resolve(null)),
    [a?.id, b?.id, ready],
  );

  return (
    <div className="space-y-5">
      <header>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Shared control
        </h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-600">
          Find the people who control two companies at once — by ownership, by a seat on the
          board, or by any combination of the two, up to four hops away.
        </p>
      </header>

      <div className="grid gap-4 sm:grid-cols-2">
        <Picker label="First company" selected={a} onSelect={setA} onClear={() => setA(null)} />
        <Picker label="Second company" selected={b} onSelect={setB} onClear={() => setB(null)} />
      </div>

      {!ready && (
        <div className="card">
          <EmptyState
            title={
              a && b && a.id === b.id
                ? "Choose two different companies"
                : "Select two companies to compare"
            }
            detail="Not sure where to start? Try the pair below — one person controls both, but by different means."
            action={
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setA({
                    id: SUGGESTION[0], name: "Bramble & Co Ltd", type: "Company",
                    jurisdiction: "GB", status: null,
                  });
                  setB({
                    id: SUGGESTION[1], name: "Thistle Retail Group Ltd", type: "Company",
                    jurisdiction: "GB", status: null,
                  });
                }}
              >
                Load the example pair
              </button>
            }
          />
        </div>
      )}

      {ready && result.status === "loading" && (
        <div className="card">
          <LoadingRows className="px-5 py-5" />
        </div>
      )}

      {ready && result.status === "error" && (
        <div className="card">
          <ErrorState error={result.error} onRetry={result.reload} />
        </div>
      )}

      {ready && result.status === "success" && result.data && (
        <Results data={result.data} />
      )}
    </div>
  );
}

function Results({ data }: { data: SharedControlResponse }) {
  return (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          {data.controllers.length === 0
            ? "No shared controllers"
            : `${data.controllers.length} shared controller${
                data.controllers.length === 1 ? "" : "s"
              }`}
        </h2>
      </div>

      {data.controllers.length === 0 ? (
        <EmptyState
          title="No common control found"
          detail="No individual reaches both companies within four hops of ownership or officership."
        />
      ) : (
        <ul className="divide-y divide-slate-100">
          {data.controllers.map((controller) => (
            <li key={controller.id} className="px-5 py-4">
              <div className="flex flex-wrap items-center gap-2">
                <Link
                  to={`/person/${encodeURIComponent(controller.id)}`}
                  className="text-sm font-medium text-slate-900 underline-offset-2
                             hover:underline"
                >
                  {controller.name}
                </Link>
                {controller.is_pep && <PepBadge />}
                <span className="text-xs text-slate-500">
                  {controller.closest_distance} hops combined
                </span>
              </div>

              {controller.routes[0] && (
                <div className="mt-2 space-y-1 text-xs">
                  <Route
                    label={data.company_a.name}
                    names={controller.routes[0].to_a}
                    edges={controller.routes[0].to_a_edges}
                  />
                  <Route
                    label={data.company_b.name}
                    names={controller.routes[0].to_b}
                    edges={controller.routes[0].to_b_edges}
                  />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Route({
  label,
  names,
  edges,
}: {
  label: string;
  names: string[];
  edges: string[];
}) {
  return (
    <p className="text-slate-600">
      <span className="mr-2 text-slate-400">to {label}:</span>
      {names.map((name, index) => (
        <span key={index}>
          {index > 0 && (
            <span className="mx-1.5 font-mono text-[10px] uppercase text-slate-400">
              &rarr; {edges[index - 1] === "OFFICER_OF" ? "officer of" : "owns"} &rarr;
            </span>
          )}
          {name}
        </span>
      ))}
    </p>
  );
}

function Picker({
  label,
  selected,
  onSelect,
  onClear,
}: {
  label: string;
  selected: EntitySummary | null;
  onSelect: (entity: EntitySummary) => void;
  onClear: () => void;
}) {
  return (
    <div className="card p-4">
      <p className="label mb-2">{label}</p>
      {selected ? (
        <div className="flex items-center justify-between gap-3">
          <span className="min-w-0 truncate text-sm font-medium text-slate-900">
            {selected.name}
          </span>
          <button
            type="button"
            onClick={onClear}
            className="shrink-0 text-xs font-medium text-slate-500 hover:text-slate-900"
          >
            Change
          </button>
        </div>
      ) : (
        <SearchBox
          placeholder="Search for a company…"
          onSelect={(entity) => {
            if (entity.type === "Company") onSelect(entity);
          }}
        />
      )}
    </div>
  );
}
