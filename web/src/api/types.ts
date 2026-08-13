/** Mirrors the Pydantic response models in `app/schemas/responses.py`. */

export interface Sanction {
  program_id: string | null;
  program: string | null;
  authority: string | null;
  listed_on: string | null;
  reference: string | null;
}

export interface EntitySummary {
  id: string;
  name: string;
  type: "Company" | "Person";
  jurisdiction: string | null;
  status: string | null;
}

export interface SearchResponse {
  query: string;
  count: number;
  results: EntitySummary[];
}

export interface DirectOwner {
  id: string;
  name: string;
  type: "Company" | "Person";
  percentage: number;
  since: string | null;
  source: string | null;
}

export interface Officer {
  id: string;
  name: string;
  role: string;
  appointed_on: string | null;
  is_pep: boolean;
}

export interface Holding {
  id: string;
  name: string;
  jurisdiction: string | null;
  percentage: number;
}

export interface Address {
  id: string | null;
  line: string | null;
  city: string | null;
  country_code: string | null;
}

export interface CompanyProfile {
  id: string;
  name: string;
  jurisdiction_code: string | null;
  jurisdiction_name: string | null;
  jurisdiction_secrecy_score: number | null;
  incorporated_on: string | null;
  status: string | null;
  registry_id: string | null;
  address: Address | null;
  direct_owners: DirectOwner[];
  officers: Officer[];
  holdings: Holding[];
  sanctions: Sanction[];
}

export interface PersonProfile {
  id: string;
  name: string;
  nationality: string | null;
  birth_year: number | null;
  is_pep: boolean;
  address: Address | null;
  holdings: Holding[];
  sanctions: Sanction[];
}

export interface ContributingPath {
  percentage: number;
  hop_ids: string[];
  hop_names: string[];
  edge_percentages: number[];
}

export interface BeneficialOwner {
  id: string;
  name: string;
  nationality: string | null;
  is_pep: boolean;
  effective_percentage: number;
  path_count: number;
  is_sanctioned: boolean;
  sanctions: Sanction[];
  contributing_paths: ContributingPath[];
}

export interface BeneficialOwnershipResponse {
  company_id: string;
  company_name: string;
  threshold: number;
  max_depth: number;
  owners: BeneficialOwner[];
  attributed_percentage: number;
  unattributed_percentage: number;
  below_threshold_count: number;
}

export interface ExposedParty {
  id: string;
  name: string;
  type: "Company" | "Person";
  effective_percentage: number;
  is_pep: boolean;
  sanctions: Sanction[];
  shortest_chain: string[];
}

export interface OwnershipCycle {
  hops: number;
  member_ids: string[];
  member_names: string[];
}

export interface SecrecyHop {
  id: string;
  name: string;
  jurisdiction_code: string;
  jurisdiction_name: string;
  secrecy_score: number;
}

export type Severity = "high" | "medium" | "info";

export interface RiskSignal {
  code: string;
  severity: Severity;
  title: string;
  detail: string;
}

export interface RiskAssessment {
  company_id: string;
  company_name: string;
  max_depth: number;
  control_threshold: number;
  sanctioned_ownership_percentage: number;
  is_blocked: boolean;
  sanctioned_contributors: ExposedParty[];
  pep_owners: ExposedParty[];
  cycles: OwnershipCycle[];
  secrecy_hops: SecrecyHop[];
  signals: RiskSignal[];
}

export interface GraphNode {
  id: string;
  name: string;
  type: "Company" | "Person";
  jurisdiction: string | null;
  is_sanctioned: boolean;
  is_pep: boolean;
  is_root: boolean;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  percentage: number;
}

export interface GraphView {
  root_id: string;
  max_depth: number;
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
}

export interface ControlRoute {
  to_a: string[];
  to_b: string[];
  to_a_edges: string[];
  to_b_edges: string[];
}

export interface SharedController {
  id: string;
  name: string;
  is_pep: boolean;
  closest_distance: number;
  routes: ControlRoute[];
}

export interface SharedControlResponse {
  company_a: EntitySummary;
  company_b: EntitySummary;
  controllers: SharedController[];
}

export interface SharedAddress {
  address_id: string;
  line: string | null;
  city: string | null;
  country_code: string | null;
  occupant_count: number;
  occupants: { id: string; name: string }[];
}

export interface DatasetStats {
  companies: number;
  people: number;
  ownership_edges: number;
  officerships: number;
  sanctioned_entities: number;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  database: { connected: boolean; error: string | null };
}

export interface CatalogueEntry {
  key: string;
  name: string;
  purpose: string;
  versus_sql: string | null;
  cypher: string;
}

export interface Scenario {
  company_id: string;
  title: string;
  subtitle: string;
  detail: string;
  tone: "high" | "medium" | "clear" | "info";
}
