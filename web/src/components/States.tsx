import type { CSSProperties, ReactNode } from "react";
import { ApiError } from "../api/client";

export function Skeleton({
  className = "",
  style,
}: {
  className?: string;
  style?: CSSProperties;
}) {
  return <div className={`skeleton ${className}`} style={style} aria-hidden />;
}

export function LoadingRows({ rows = 4, className = "" }: { rows?: number; className?: string }) {
  return (
    <div className={`space-y-2.5 ${className}`} role="status" aria-label="Loading">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="flex items-center gap-3">
          <Skeleton className="h-9 w-9 rounded-full" />
          <div className="flex-1 space-y-1.5">
            <Skeleton className="h-3" style={{ width: `${70 - index * 8}%` }} />
            <Skeleton className="h-2.5 w-1/3" />
          </div>
        </div>
      ))}
      <span className="sr-only">Loading</span>
    </div>
  );
}

export function EmptyState({
  title,
  detail,
  action,
}: {
  title: string;
  detail?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-slate-100">
        <svg viewBox="0 0 24 24" className="h-5 w-5 text-slate-400" fill="none" strokeWidth="1.7"
             stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.6-3.6" />
        </svg>
      </div>
      <p className="text-sm font-medium text-slate-900">{title}</p>
      {detail && <p className="mt-1 max-w-sm text-sm text-slate-500">{detail}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

/**
 * Renders whatever went wrong.
 *
 * The database being unreachable is treated as its own case rather than folded
 * into a generic failure: it is the one error where the user can see it is not
 * their fault, and where retrying is genuinely likely to work.
 */
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const apiError = error instanceof ApiError ? error : null;

  if (apiError?.isDatabaseDown || apiError?.code === "network_error") {
    return <DatabaseDown message={apiError.message} onRetry={onRetry} />;
  }

  const message =
    apiError?.message ??
    (error instanceof Error ? error.message : "An unexpected error occurred.");

  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-red-50">
        <svg viewBox="0 0 24 24" className="h-5 w-5 text-red-600" fill="none" strokeWidth="1.8"
             stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="9" />
          <path d="M12 8v5M12 16.5v.01" />
        </svg>
      </div>
      <p className="text-sm font-medium text-slate-900">
        {apiError?.isNotFound ? "Not found" : "Something went wrong"}
      </p>
      <p className="mt-1 max-w-md text-sm text-slate-500">{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn btn-secondary mt-4">
          Try again
        </button>
      )}
    </div>
  );
}

export function DatabaseDown({
  message,
  onRetry,
}: {
  message?: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-full bg-amber-50">
        <svg viewBox="0 0 24 24" className="h-5.5 w-5.5 text-amber-600" fill="none"
             strokeWidth="1.7" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
          <ellipse cx="12" cy="6" rx="7.5" ry="3" />
          <path d="M4.5 6v12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V6" />
          <path d="M4.5 12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3" />
          <path d="m3 3 18 18" className="text-amber-500" />
        </svg>
      </div>
      <p className="text-sm font-semibold text-slate-900">Graph database unreachable</p>
      <p className="mt-1.5 max-w-md text-sm text-slate-500">
        {message ??
          "The application could not reach CognoDB. The interface is working; the data layer is not."}
      </p>
      <p className="mt-3 max-w-md text-xs text-slate-400">
        Check that the CognoDB instance is running and that <code className="font-mono">COGNODB_URI</code>{" "}
        and <code className="font-mono">COGNODB_PASSWORD</code> are set correctly.
      </p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn btn-primary mt-5">
          Retry connection
        </button>
      )}
    </div>
  );
}

export function InlineSpinner({ className = "" }: { className?: string }) {
  return (
    <svg
      className={`h-4 w-4 animate-spin text-slate-400 ${className}`}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden
    >
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="3" opacity="0.25" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}
