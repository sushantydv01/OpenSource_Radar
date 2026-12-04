/**
 * Canonical TypeScript contracts for OpenSource Radar (Phase 2 aligned).
 * Mirrors src/radar/contracts/common.py — do not diverge independently.
 */

export const API_VERSION = "1.0.0" as const;
export const SCHEMA_VERSION = "1.0.0" as const;
export const SCORING_MODEL_VERSION = "1.0.0" as const;

export type EcosystemId = "npm" | "pypi";

export type GraphResolutionStatus =
  | "RESOLVED_EXACT"
  | "RESOLVED_PRIOR_VERSION"
  | "DECLARED_ONLY_FALLBACK"
  | "UNAVAILABLE";

export type SilverGraphStatus =
  | "RESOLVED_WITH_EDGES"
  | "RESOLVED_EMPTY_LEAF"
  | "UNAVAILABLE_404"
  | "ERROR";

export type SeverityBucket = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "UNKNOWN";

export type ExposureTier =
  | "CRITICAL_EXPOSURE"
  | "HIGH_EXPOSURE"
  | "MODERATE_LOW_EXPOSURE"
  | "UNSCORED_EXPOSURE"
  | "NO_KNOWN_ADVISORIES";

export type RiskTier = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export type FreshnessStatus = "FRESH" | "PARTIAL" | "STALE" | "DEGRADED";

export type RepoMappingConfidence =
  | "EXACT"
  | "SHORTHAND_NORMALIZED"
  | "SUBPATH_STRIPPED"
  | "REDIRECT_FOLLOWED"
  | "MONOREPO"
  | "MISSING";

export type SelectionCriterionId =
  | "adoption_momentum"
  | "maintenance_health"
  | "security_posture"
  | "dependency_hygiene"
  | "license_clarity";

export type SelectionScenarioId =
  | "BALANCED"
  | "SECURITY_FIRST"
  | "ADOPTION_FIRST"
  | "MAINTENANCE_FIRST"
  | "ENTERPRISE_COMPLIANCE";

export const CANONICAL_SELECTION_CRITERIA: readonly SelectionCriterionId[] = [
  "adoption_momentum",
  "maintenance_health",
  "security_posture",
  "dependency_hygiene",
  "license_clarity",
] as const;

export const CANONICAL_SELECTION_SCENARIOS: readonly SelectionScenarioId[] = [
  "BALANCED",
  "SECURITY_FIRST",
  "ADOPTION_FIRST",
  "MAINTENANCE_FIRST",
  "ENTERPRISE_COMPLIANCE",
] as const;

export type ErrorCode =
  | "BAD_REQUEST"
  | "INVALID_ECOSYSTEM"
  | "PACKAGE_NOT_FOUND"
  | "SNAPSHOT_NOT_FOUND"
  | "VALIDATION_ERROR"
  | "RATE_LIMITED"
  | "UPSTREAM_DATA_UNAVAILABLE"
  | "INTERNAL_ERROR";

export interface ProvenanceEnvelope {
  source_url: string;
  fetched_at_utc: string;
  http_status: number;
  etag: string | null;
  payload_sha256: string;
  pipeline_run_id: string;
  schema_version: string;
}

export interface SourceAttributionItem {
  source_id: string;
  display_name: string;
  license: string;
  url: string;
  window_note: string | null;
}

export interface FreshnessMeta {
  snapshot_date: string;
  pipeline_run_id: string;
  generated_at_utc: string;
  t0_baseline_date: string;
  status: FreshnessStatus;
  stale_sources: string[];
  data_completeness_pct: number;
  caveats: string[];
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface ApiResponse<T> {
  api_version: typeof API_VERSION;
  gold_schema_version: string;
  freshness: FreshnessMeta;
  attribution: SourceAttributionItem[];
  pagination?: PaginationMeta;
  data: T;
}

export interface ApiErrorEnvelope {
  api_version: typeof API_VERSION;
  error: {
    code: ErrorCode;
    message: string;
    details?: Record<string, unknown>;
    request_id: string;
    timestamp_utc: string;
  };
}

export interface HealthPayload {
  status: "ok" | "degraded";
  mode: "static" | "fastapi";
  duckdb_version: string | null;
  duckdb_memory_limit: string | null;
  schema_version: string;
}

export function makePackageSlug(packageName: string): string {
  const lowered = packageName.trim().toLowerCase();
  const withoutAt = lowered.startsWith("@") ? `at-${lowered.slice(1)}` : lowered;
  return withoutAt.replace(/\//g, "--");
}
