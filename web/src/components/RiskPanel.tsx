import { Link } from "react-router-dom";
import type { RiskAssessment, RiskSignal } from "../api/types";
import { Badge, type Tone } from "./Badge";
import { chain, closedChain, percent } from "../lib/format";

const SEVERITY_TONE: Record<RiskSignal["severity"], Tone> = {
  high: "high",
  medium: "medium",
  info: "info",
};

export function RiskVerdict({ risk }: { risk: RiskAssessment }) {
  const { sanctioned_ownership_percentage: exposure, control_threshold: threshold } = risk;
  const blocked = risk.is_blocked;
  const hasExposure = exposure > 0;

  const tone = blocked ? "high" : hasExposure ? "medium" : "clear";
  const styles = {
    high: "border-red-200 bg-red-50",
    medium: "border-amber-200 bg-amber-50",
    clear: "border-emerald-200 bg-emerald-50",
  }[tone];

  return (
    <section className={`rounded-lg border p-5 ${styles}`} aria-live="polite">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="label">Sanctions screening</p>
          <h2 className="mt-1 text-lg font-semibold tracking-tight text-slate-900">
            {blocked
              ? "Blocked under the 50% rule"
              : hasExposure
                ? "Exposure below the control threshold"
                : "No sanctions exposure identified"}
          </h2>
          <p className="mt-1 max-w-xl text-sm text-slate-600">
            {blocked ? (
              <>
                Sanctioned parties hold <strong>{percent(exposure)}</strong> in aggregate, at or
                above the {percent(threshold, 0)} threshold. The entity is treated as blocked
                even though it is not itself listed.
              </>
            ) : hasExposure ? (
              <>
                Sanctioned parties hold <strong>{percent(exposure)}</strong>, under the{" "}
                {percent(threshold, 0)} threshold. Reportable, but not blocked.
              </>
            ) : (
              <>
                No sanctioned party was found on any ownership chain within{" "}
                {risk.max_depth} hops.
              </>
            )}
          </p>
        </div>

        <div className="text-right">
          <p
            className={`tnum text-4xl font-semibold tracking-tight ${
              blocked ? "text-red-700" : hasExposure ? "text-amber-700" : "text-emerald-700"
            }`}
          >
            {percent(exposure)}
          </p>
          <p className="text-xs text-slate-500">aggregate sanctioned ownership</p>
        </div>
      </div>

      <ThresholdBar exposure={exposure} threshold={threshold} blocked={blocked} />

      {risk.sanctioned_contributors.length > 0 && (
        <ul className="mt-4 space-y-1.5 border-t border-slate-900/5 pt-3">
          {risk.sanctioned_contributors.map((party) => (
            <li key={party.id} className="flex flex-wrap items-baseline gap-x-2 text-sm">
              <span className="tnum w-16 shrink-0 font-semibold text-slate-900">
                {percent(party.effective_percentage)}
              </span>
              <Link
                to={
                  party.type === "Company"
                    ? `/company/${encodeURIComponent(party.id)}`
                    : `/person/${encodeURIComponent(party.id)}`
                }
                className="font-medium text-slate-900 underline-offset-2 hover:underline"
              >
                {party.name}
              </Link>
              <span className="text-slate-500">
                {party.shortest_chain.length > 2 && `via ${chain(party.shortest_chain.slice(1, -1))}`}
                {party.shortest_chain.length === 2 && "held directly"}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Where the aggregate sits relative to the line that decides the outcome. */
function ThresholdBar({
  exposure,
  threshold,
  blocked,
}: {
  exposure: number;
  threshold: number;
  blocked: boolean;
}) {
  return (
    <div className="mt-4">
      <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-white/70 ring-1 ring-inset ring-slate-900/5">
        <div
          className={`h-full rounded-full transition-[width] duration-500 ${
            blocked ? "bg-red-500" : exposure > 0 ? "bg-amber-500" : "bg-emerald-500"
          }`}
          style={{ width: `${Math.min(exposure, 100)}%` }}
        />
        <div
          className="absolute inset-y-0 w-px bg-slate-900/50"
          style={{ left: `${threshold}%` }}
          aria-hidden
        />
      </div>
      {/* The threshold caption is positioned against the same percentage as the
          tick mark above it, so the label and the line it explains stay aligned
          whatever the threshold is set to. */}
      <div className="relative mt-1 h-4 text-[11px] text-slate-500">
        <span className="absolute left-0">0%</span>
        <span
          className="absolute -translate-x-1/2 whitespace-nowrap font-medium text-slate-600"
          style={{ left: `${threshold}%` }}
        >
          {percent(threshold, 0)} control threshold
        </span>
        <span className="absolute right-0">100%</span>
      </div>
    </div>
  );
}

export function RiskSignals({ risk }: { risk: RiskAssessment }) {
  return (
    <div className="card">
      <div className="card-header">
        <h3 className="card-title">Risk signals</h3>
        <span className="text-xs text-slate-500">within {risk.max_depth} hops</span>
      </div>
      <ul className="divide-y divide-slate-100">
        {risk.signals.map((signal) => (
          <li key={signal.code} className="flex gap-3 px-5 py-3.5">
            <Badge tone={SEVERITY_TONE[signal.severity]} className="mt-0.5 shrink-0">
              {signal.severity === "info" ? "clear" : signal.severity}
            </Badge>
            <div className="min-w-0">
              <p className="text-sm font-medium text-slate-900">{signal.title}</p>
              <p className="mt-0.5 text-sm leading-relaxed text-slate-600">{signal.detail}</p>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function OpacityPanel({ risk }: { risk: RiskAssessment }) {
  if (risk.secrecy_hops.length === 0 && risk.cycles.length === 0) return null;

  return (
    <div className="card">
      <div className="card-header">
        <h3 className="card-title">Structural opacity</h3>
      </div>
      <div className="space-y-4 px-5 py-4">
        {risk.secrecy_hops.length > 0 && (
          <div>
            <p className="label mb-2">High-secrecy jurisdictions on the chain</p>
            <ul className="space-y-1.5">
              {risk.secrecy_hops.map((hop) => (
                <li key={hop.id} className="flex items-baseline justify-between gap-3 text-sm">
                  <Link
                    to={`/company/${encodeURIComponent(hop.id)}`}
                    className="truncate text-slate-900 underline-offset-2 hover:underline"
                  >
                    {hop.name}
                  </Link>
                  <span className="shrink-0 text-slate-500">
                    {hop.jurisdiction_name}
                    <span className="tnum ml-2 text-slate-400">
                      secrecy {hop.secrecy_score.toFixed(0)}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {risk.cycles.length > 0 && (
          <div>
            <p className="label mb-2">Circular shareholding</p>
            <ul className="space-y-1.5">
              {risk.cycles.map((cycle) => (
                <li key={cycle.member_ids.join("-")} className="text-sm text-slate-700">
                  <span className="tnum mr-2 text-slate-400">{cycle.hops} hops</span>
                  {closedChain(cycle.member_names)}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
