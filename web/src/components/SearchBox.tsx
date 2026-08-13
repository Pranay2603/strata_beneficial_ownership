import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { EntitySummary } from "../api/types";
import { useAsync, useDebounced } from "../lib/useAsync";
import { flag } from "../lib/format";
import { EmptyState, InlineSpinner } from "./States";

export function SearchBox({
  autoFocus = false,
  placeholder = "Search companies and individuals…",
  size = "default",
  onSelect,
}: {
  autoFocus?: boolean;
  placeholder?: string;
  size?: "default" | "large";
  /** When provided, selecting a result calls this instead of navigating. */
  onSelect?: (entity: EntitySummary) => void;
}) {
  const [term, setTerm] = useState("");
  const [open, setOpen] = useState(false);
  const [highlighted, setHighlighted] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  // Two characters is the API minimum, and debouncing keeps a fast typist from
  // issuing a query per keystroke against a 0.5 vCPU instance.
  const debounced = useDebounced(term.trim(), 250);
  const enabled = debounced.length >= 2;

  const { status, data, error } = useAsync(
    (signal) => (enabled ? api.search(debounced, signal) : Promise.resolve(null)),
    [debounced, enabled],
  );

  const results: EntitySummary[] = data?.results ?? [];

  useEffect(() => setHighlighted(0), [debounced]);

  useEffect(() => {
    const onClickOutside = (event: MouseEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  const go = (entity: EntitySummary) => {
    setOpen(false);
    setTerm("");
    if (onSelect) {
      onSelect(entity);
      return;
    }
    navigate(
      entity.type === "Company"
        ? `/company/${encodeURIComponent(entity.id)}`
        : `/person/${encodeURIComponent(entity.id)}`,
    );
  };

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (!open || results.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setHighlighted((index) => (index + 1) % results.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setHighlighted((index) => (index - 1 + results.length) % results.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      const entity = results[highlighted];
      if (entity) go(entity);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  };

  const large = size === "large";

  return (
    <div ref={containerRef} className="relative w-full">
      <div className="relative">
        <svg
          viewBox="0 0 24 24"
          className={`pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400
                      ${large ? "h-5 w-5" : "h-4 w-4"}`}
          fill="none" strokeWidth="1.8" stroke="currentColor" strokeLinecap="round"
          aria-hidden
        >
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.6-3.6" />
        </svg>
        <input
          type="search"
          value={term}
          autoFocus={autoFocus}
          placeholder={placeholder}
          aria-label="Search companies and individuals"
          onChange={(event) => {
            setTerm(event.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={onKeyDown}
          className={`w-full rounded-lg border border-slate-300 bg-white text-slate-900
                      placeholder:text-slate-400 focus:border-slate-400 focus:outline-none
                      focus:ring-2 focus:ring-slate-900/10
                      ${large ? "py-3 pl-11 pr-11 text-base" : "py-2 pl-9 pr-9 text-sm"}`}
        />
        {enabled && status === "loading" && (
          <InlineSpinner className="absolute right-3 top-1/2 -translate-y-1/2" />
        )}
      </div>

      {open && enabled && (
        <div
          className="absolute z-30 mt-1.5 max-h-96 w-full overflow-y-auto rounded-lg border
                     border-slate-200 bg-white py-1 shadow-lg"
          role="listbox"
        >
          {status === "loading" && (
            <p className="px-3 py-6 text-center text-sm text-slate-400">Searching…</p>
          )}

          {status === "error" && (
            <p className="px-3 py-6 text-center text-sm text-slate-500">
              {error instanceof Error ? error.message : "Search failed."}
            </p>
          )}

          {status === "success" && results.length === 0 && (
            <EmptyState
              title="No matches"
              detail={`Nothing in the registry matches “${debounced}”.`}
            />
          )}

          {results.map((entity, index) => (
            <button
              key={`${entity.type}-${entity.id}`}
              type="button"
              role="option"
              aria-selected={index === highlighted}
              onMouseEnter={() => setHighlighted(index)}
              onClick={() => go(entity)}
              className={`flex w-full items-center gap-3 px-3 py-2 text-left
                          ${index === highlighted ? "bg-slate-50" : ""}`}
            >
              <span
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-[10px]
                            font-semibold ${
                              entity.type === "Person"
                                ? "bg-sky-50 text-sky-700"
                                : "bg-slate-100 text-slate-600"
                            }`}
              >
                {entity.type === "Person" ? "IND" : "CO"}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm text-slate-900">{entity.name}</span>
                <span className="block truncate text-xs text-slate-500">
                  {flag(entity.jurisdiction)} {entity.jurisdiction ?? "—"}
                  {entity.status ? ` · ${entity.status}` : ""}
                </span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
