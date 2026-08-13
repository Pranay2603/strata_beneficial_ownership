import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Scenario } from "../api/types";
import { useAsync } from "../lib/useAsync";
import { SearchBox } from "../components/SearchBox";
import { ErrorState, Skeleton } from "../components/States";

const TONE_ACCENT: Record<Scenario["tone"], string> = {
  high: "border-l-red-500",
  medium: "border-l-amber-500",
  clear: "border-l-emerald-500",
  info: "border-l-sky-500",
};

export function Home() {
  // Static metadata, so the guidance still renders when the database is down.
  const scenarios = useAsync((signal) => api.scenarios(signal), []);
  const stats = useAsync((signal) => api.stats(signal), []);

  return (
    <div className="space-y-8">
      <section className="pt-6 pb-2 text-center">
        <h1 className="text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">
          Who really owns this company?
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-[15px] leading-relaxed text-slate-600">
          Ownership is layered, cross-border, and often deliberately obscured. Strata traces
          control through every chain of shareholdings, works out who ultimately benefits, and
          screens the result against sanctions and politically exposed persons.
        </p>
        <div className="mx-auto mt-6 max-w-xl">
          <SearchBox autoFocus size="large" placeholder="Search a company or individual…" />
        </div>
      </section>

      <section>
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="text-sm font-semibold tracking-tight text-slate-900">
            Start with a case
          </h2>
          <p className="text-xs text-slate-500">
            Each one demonstrates a different question the graph answers
          </p>
        </div>

        {scenarios.status === "loading" && (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, index) => (
              <Skeleton key={index} className="h-28" />
            ))}
          </div>
        )}

        {scenarios.status === "error" && (
          <div className="card">
            <ErrorState error={scenarios.error} onRetry={scenarios.reload} />
          </div>
        )}

        {scenarios.status === "success" && (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {scenarios.data.map((scenario) => (
              <Link
                key={scenario.company_id}
                to={`/company/${encodeURIComponent(scenario.company_id)}`}
                className={`card border-l-4 p-4 transition-shadow hover:shadow-md
                            ${TONE_ACCENT[scenario.tone]}`}
              >
                <p className="text-sm font-semibold text-slate-900">{scenario.title}</p>
                <p className="mt-0.5 text-xs font-medium text-slate-500">{scenario.subtitle}</p>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{scenario.detail}</p>
              </Link>
            ))}
          </div>
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <h2 className="card-title">Registry contents</h2>
          <Link
            to="/insights"
            className="text-xs font-medium text-slate-600 underline-offset-2 hover:underline"
          >
            Explore patterns &rarr;
          </Link>
        </div>

        {stats.status === "loading" && (
          <div className="grid grid-cols-2 gap-px bg-slate-100 sm:grid-cols-5">
            {Array.from({ length: 5 }).map((_, index) => (
              <div key={index} className="bg-white p-4">
                <Skeleton className="h-7 w-16" />
                <Skeleton className="mt-2 h-3 w-24" />
              </div>
            ))}
          </div>
        )}

        {stats.status === "error" && (
          <ErrorState error={stats.error} onRetry={stats.reload} />
        )}

        {stats.status === "success" && (
          <dl className="grid grid-cols-2 gap-px bg-slate-100 sm:grid-cols-5">
            <Stat label="Companies" value={stats.data.companies} />
            <Stat label="Individuals" value={stats.data.people} />
            <Stat label="Shareholdings" value={stats.data.ownership_edges} />
            <Stat label="Officer roles" value={stats.data.officerships} />
            <Stat label="Sanctioned parties" value={stats.data.sanctioned_entities} emphasis />
          </dl>
        )}
      </section>
    </div>
  );
}

function Stat({
  label,
  value,
  emphasis = false,
}: {
  label: string;
  value: number;
  emphasis?: boolean;
}) {
  return (
    <div className="bg-white p-4">
      <dd
        className={`tnum text-2xl font-semibold tracking-tight ${
          emphasis ? "text-red-700" : "text-slate-900"
        }`}
      >
        {value.toLocaleString()}
      </dd>
      <dt className="mt-0.5 text-xs text-slate-500">{label}</dt>
    </div>
  );
}
