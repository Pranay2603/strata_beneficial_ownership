import type {
  BeneficialOwnershipResponse,
  CatalogueEntry,
  CompanyProfile,
  DatasetStats,
  GraphView,
  HealthResponse,
  OwnershipCycle,
  PersonProfile,
  RiskAssessment,
  Scenario,
  SearchResponse,
  SharedAddress,
  SharedControlResponse,
} from "./types";

/**
 * An error the API reported in its own envelope.
 *
 * `code` is what the UI branches on: `database_unavailable` gets a dedicated
 * screen with a retry action, everything else gets the generic error state.
 */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }

  get isDatabaseDown(): boolean {
    return this.code === "database_unavailable";
  }

  get isNotFound(): boolean {
    return this.code === "not_found";
  }
}

interface ErrorEnvelope {
  error?: { code?: string; message?: string };
}

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, { signal, headers: { Accept: "application/json" } });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    // The request never reached the server: offline, DNS, or the API is down.
    throw new ApiError(
      "network_error",
      "Could not reach the server. Check your connection and try again.",
      0,
    );
  }

  if (!response.ok) {
    let code = "internal_error";
    let message = `Request failed with status ${response.status}.`;
    try {
      const body = (await response.json()) as ErrorEnvelope;
      if (body.error?.code) code = body.error.code;
      if (body.error?.message) message = body.error.message;
    } catch {
      // A non-JSON error body (a proxy timeout page, say). Keep the defaults.
    }
    throw new ApiError(code, message, response.status);
  }

  return (await response.json()) as T;
}

const query = (params: Record<string, string | number | undefined>): string => {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
};

export const api = {
  health: (signal?: AbortSignal) => request<HealthResponse>("/api/health", signal),

  scenarios: (signal?: AbortSignal) => request<Scenario[]>("/api/scenarios", signal),

  stats: (signal?: AbortSignal) => request<DatasetStats>("/api/stats", signal),

  search: (q: string, signal?: AbortSignal) =>
    request<SearchResponse>(`/api/search${query({ q, limit: 20 })}`, signal),

  company: (id: string, signal?: AbortSignal) =>
    request<CompanyProfile>(`/api/companies/${encodeURIComponent(id)}`, signal),

  person: (id: string, signal?: AbortSignal) =>
    request<PersonProfile>(`/api/people/${encodeURIComponent(id)}`, signal),

  beneficialOwners: (
    id: string,
    options: { threshold?: number; maxDepth?: number } = {},
    signal?: AbortSignal,
  ) =>
    request<BeneficialOwnershipResponse>(
      `/api/companies/${encodeURIComponent(id)}/beneficial-owners` +
        query({ threshold: options.threshold, max_depth: options.maxDepth }),
      signal,
    ),

  risk: (id: string, maxDepth?: number, signal?: AbortSignal) =>
    request<RiskAssessment>(
      `/api/companies/${encodeURIComponent(id)}/risk${query({ max_depth: maxDepth })}`,
      signal,
    ),

  graph: (id: string, maxDepth?: number, signal?: AbortSignal) =>
    request<GraphView>(
      `/api/companies/${encodeURIComponent(id)}/graph${query({ max_depth: maxDepth })}`,
      signal,
    ),

  sharedControl: (a: string, b: string, signal?: AbortSignal) =>
    request<SharedControlResponse>(`/api/control/shared${query({ a, b })}`, signal),

  cycles: (signal?: AbortSignal) =>
    request<OwnershipCycle[]>("/api/insights/cycles", signal),

  sharedAddresses: (signal?: AbortSignal) =>
    request<SharedAddress[]>("/api/insights/shared-addresses", signal),

  queries: (signal?: AbortSignal) =>
    request<CatalogueEntry[]>("/api/queries", signal),
};
