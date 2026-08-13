import type { ReactNode } from "react";

export type Tone = "high" | "medium" | "clear" | "info" | "neutral";

/**
 * Colour is reserved for risk. Red and amber never decorate anything here —
 * if a badge is red, something is actually wrong.
 */
const TONE_CLASSES: Record<Tone, string> = {
  high: "bg-red-50 text-red-700 ring-red-600/20",
  medium: "bg-amber-50 text-amber-800 ring-amber-600/20",
  clear: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  info: "bg-sky-50 text-sky-700 ring-sky-600/20",
  neutral: "bg-slate-100 text-slate-600 ring-slate-500/15",
};

export function Badge({
  tone = "neutral",
  children,
  className = "",
}: {
  tone?: Tone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px]
                  font-medium ring-1 ring-inset ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

export function SanctionBadge() {
  return (
    <Badge tone="high">
      <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" strokeWidth="2.4"
           stroke="currentColor" strokeLinecap="round" aria-hidden>
        <circle cx="12" cy="12" r="9" />
        <path d="m5.6 5.6 12.8 12.8" />
      </svg>
      Sanctioned
    </Badge>
  );
}

export function PepBadge() {
  return <Badge tone="medium">PEP</Badge>;
}

export function TypeBadge({ type }: { type: "Company" | "Person" }) {
  return (
    <Badge tone="neutral">
      {type === "Person" ? "Individual" : "Company"}
    </Badge>
  );
}
