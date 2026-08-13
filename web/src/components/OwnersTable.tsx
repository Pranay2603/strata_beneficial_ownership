import { useState } from "react";
import { Link } from "react-router-dom";
import type { BeneficialOwnershipResponse } from "../api/types";
import { PepBadge, SanctionBadge } from "./Badge";
import { EmptyState } from "./States";
import { percent } from "../lib/format";

/**
 * Beneficial owners with the evidence behind each figure.
 *
 * The total is the answer, but an analyst cannot act on a number they cannot
 * justify, so every row expands into the individual chains that produced it.
 * Hovering a chain traces it on the graph.
 */
export function OwnersTable({
  result,
  onHoverPath,
}: {
  result: BeneficialOwnershipResponse;
  onHoverPath?: (hopIds: string[] | null) => void;
}) {
  const [expanded, setExpanded] = useState<string | null>(null);

  if (result.owners.length === 0) {
    return (
      <EmptyState
        title="No beneficial owner above the threshold"
        detail={
          result.attributed_percentage > 0
            ? `${percent(result.attributed_percentage)} of this company traces to individuals, ` +
              `but no single person reaches the ${percent(result.threshold, 0)} reporting threshold.`
            : `No natural person could be reached within ${result.max_depth} ownership hops. ` +
              `Ownership dead-ends in corporate holders.`
        }
      />
    );
  }

  return (
    <ul className="divide-y divide-slate-100">
      {result.owners.map((owner) => {
        const isOpen = expanded === owner.id;
        return (
          <li key={owner.id}>
            <div className="flex items-center gap-3 px-5 py-3">
              <span className="tnum w-16 shrink-0 text-right text-base font-semibold text-slate-900">
                {percent(owner.effective_percentage)}
              </span>

              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/person/${encodeURIComponent(owner.id)}`}
                    className="truncate text-sm font-medium text-slate-900 underline-offset-2
                               hover:underline"
                  >
                    {owner.name}
                  </Link>
                  {owner.is_sanctioned && <SanctionBadge />}
                  {owner.is_pep && <PepBadge />}
                </div>
                <p className="mt-0.5 text-xs text-slate-500">
                  {owner.nationality ?? "—"} ·{" "}
                  {owner.path_count === 1
                    ? "1 ownership chain"
                    : `${owner.path_count} ownership chains`}
                </p>
              </div>

              {owner.contributing_paths.length > 0 && (
                <button
                  type="button"
                  onClick={() => setExpanded(isOpen ? null : owner.id)}
                  aria-expanded={isOpen}
                  className="shrink-0 rounded-md px-2 py-1 text-xs font-medium text-slate-600
                             hover:bg-slate-50 hover:text-slate-900"
                >
                  {isOpen ? "Hide" : "Show"} chains
                </button>
              )}
            </div>

            {isOpen && (
              <ol
                className="space-y-1 border-t border-slate-100 bg-slate-50/60 px-5 py-3"
                onMouseLeave={() => onHoverPath?.(null)}
              >
                {owner.contributing_paths.map((path, index) => (
                  <li
                    key={index}
                    onMouseEnter={() => onHoverPath?.(path.hop_ids)}
                    className="flex cursor-default items-baseline gap-3 rounded px-2 py-1 text-xs
                               hover:bg-white"
                  >
                    <span className="tnum w-14 shrink-0 text-right font-semibold text-slate-700">
                      {percent(path.percentage)}
                    </span>
                    <span className="min-w-0 flex-1 text-slate-600">
                      {path.hop_names.map((name, hop) => (
                        <span key={hop}>
                          {hop > 0 && (
                            <span className="tnum mx-1.5 text-slate-400">
                              &rarr;{" "}
                              {percent(path.edge_percentages[hop - 1] ?? 0, 0)}
                              {" of "}
                            </span>
                          )}
                          {name}
                        </span>
                      ))}
                    </span>
                  </li>
                ))}
              </ol>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** How much of the company could be traced to real people, and how much could not. */
export function AttributionBar({ result }: { result: BeneficialOwnershipResponse }) {
  const attributed = result.attributed_percentage;
  const opaque = attributed < 60;

  return (
    <div className="px-5 py-4">
      <div className="flex items-baseline justify-between">
        <p className="label">Traced to individuals</p>
        <p className="tnum text-sm font-semibold text-slate-900">{percent(attributed)}</p>
      </div>
      <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
        <div
          className={`h-full rounded-full ${opaque ? "bg-amber-500" : "bg-slate-800"}`}
          style={{ width: `${Math.min(attributed, 100)}%` }}
        />
      </div>
      <p className="mt-2 text-xs text-slate-500">
        {opaque ? (
          <>
            <strong className="font-medium text-amber-700">
              {percent(result.unattributed_percentage)} unattributable
            </strong>{" "}
            — ownership dead-ends in corporate holders within {result.max_depth} hops.
          </>
        ) : (
          <>
            {percent(result.unattributed_percentage)} could not be traced to a natural person
            within {result.max_depth} hops.
          </>
        )}
        {result.below_threshold_count > 0 && (
          <>
            {" "}
            {result.below_threshold_count} holder
            {result.below_threshold_count === 1 ? "" : "s"} below the{" "}
            {percent(result.threshold, 0)} threshold {result.below_threshold_count === 1 ? "is" : "are"}{" "}
            not listed.
          </>
        )}
      </p>
    </div>
  );
}
