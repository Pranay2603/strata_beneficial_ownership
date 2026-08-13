import type { ReactNode } from "react";
import { NavLink, Link } from "react-router-dom";
import { api } from "../api/client";
import { useAsync } from "../lib/useAsync";
import { SearchBox } from "./SearchBox";

const NAV = [
  { to: "/", label: "Explore", end: true },
  { to: "/compare", label: "Compare", end: false },
  { to: "/insights", label: "Insights", end: false },
];

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-3
                        sm:px-6 lg:px-8">
          <Link to="/" className="flex shrink-0 items-center gap-2.5">
            <Logo />
            <span className="text-[15px] font-semibold tracking-tight text-slate-900">
              Strata
            </span>
          </Link>

          <nav className="order-3 flex gap-1 sm:order-none">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `rounded-md px-2.5 py-1.5 text-sm transition-colors ${
                    isActive
                      ? "bg-slate-100 font-medium text-slate-900"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="ml-auto w-full max-w-md sm:w-auto sm:flex-1">
            <SearchBox />
          </div>

          <DatabaseStatus />
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">{children}</main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-4 text-xs text-slate-500 sm:px-6 lg:px-8">
          <p>
            <strong className="font-semibold text-slate-600">All data is synthetic.</strong>{" "}
            Company names, individuals, sanctions listings and PEP designations are fictional
            and generated for demonstration. Nothing here refers to a real person or entity.
          </p>
          <p className="mt-1">
            Ownership graph stored in CognoDB · thresholds follow the 25% beneficial-owner
            standard and OFAC&rsquo;s 50% aggregation rule.
          </p>
        </div>
      </footer>
    </div>
  );
}

/**
 * A persistent connectivity indicator.
 *
 * With a database this small and a free hosting tier that idles, "is it me or
 * is it the app?" is a real question. Answering it in the chrome costs one
 * request and removes the ambiguity.
 */
function DatabaseStatus() {
  const { data, status } = useAsync((signal) => api.health(signal), []);

  if (status === "loading") return null;

  const connected = status === "success" && data?.database.connected === true;

  return (
    <span
      className="flex shrink-0 items-center gap-1.5 text-xs text-slate-500"
      title={
        connected
          ? "Connected to CognoDB"
          : (data?.database.error ?? "CognoDB is unreachable")
      }
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${connected ? "bg-emerald-500" : "bg-amber-500"}`}
        aria-hidden
      />
      <span className="hidden sm:inline">{connected ? "Connected" : "Database offline"}</span>
    </span>
  );
}

function Logo() {
  return (
    <svg viewBox="0 0 32 32" className="h-7 w-7" aria-hidden>
      <rect width="32" height="32" rx="7" className="fill-slate-900" />
      <g fill="none" stroke="currentColor" className="text-sky-400" strokeWidth="2.2"
         strokeLinecap="round">
        <path d="M16 9v4M9.5 20v-2.5a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2V20" />
      </g>
      <g className="fill-sky-400">
        <circle cx="16" cy="7.5" r="2.6" />
        <circle cx="9.5" cy="22.5" r="2.6" />
        <circle cx="22.5" cy="22.5" r="2.6" />
      </g>
    </svg>
  );
}
