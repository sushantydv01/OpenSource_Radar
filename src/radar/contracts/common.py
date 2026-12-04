"""Canonical Pydantic v2 shared contracts (Phase 2 CANONICAL_DATA_MODEL & API Contracts)."""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

API_VERSION: Literal["1.0.0"] = "1.0.0"
SCHEMA_VERSION = "1.0.0"
SCORING_MODEL_VERSION = "1.0.0"

EcosystemId = Literal["npm", "pypi"]

# Analytical/Gold/API dependency resolution states (reconciled in Phase 2 audit)
GraphResolutionStatus = Literal[
    "RESOLVED_EXACT",
    "RESOLVED_PRIOR_VERSION",
    "DECLARED_ONLY_FALLBACK",
    "UNAVAILABLE",
]

# Silver raw/upstream graph fetch states
SilverGraphStatus = Literal[
    "RESOLVED_WITH_EDGES",
    "RESOLVED_EMPTY_LEAF",
    "UNAVAILABLE_404",
    "ERROR",
]

SeverityBucket = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]
ExposureTier = Literal[
    "CRITICAL_EXPOSURE",
    "HIGH_EXPOSURE",
    "MODERATE_LOW_EXPOSURE",
    "UNSCORED_EXPOSURE",
    "NO_KNOWN_ADVISORIES",
]
RiskTier = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
FreshnessStatus = Literal["FRESH", "PARTIAL", "STALE", "DEGRADED"]
RepoMappingConfidence = Literal[
    "EXACT",
    "SHORTHAND_NORMALIZED",
    "SUBPATH_STRIPPED",
    "REDIRECT_FOLLOWED",
    "MONOREPO",
    "MISSING",
]

SelectionCriterionId = Literal[
    "adoption_momentum",
    "maintenance_health",
    "security_posture",
    "dependency_hygiene",
    "license_clarity",
]

SelectionScenarioId = Literal[
    "BALANCED",
    "SECURITY_FIRST",
    "ADOPTION_FIRST",
    "MAINTENANCE_FIRST",
    "ENTERPRISE_COMPLIANCE",
]

CANONICAL_SELECTION_CRITERIA: tuple[SelectionCriterionId, ...] = (
    "adoption_momentum",
    "maintenance_health",
    "security_posture",
    "dependency_hygiene",
    "license_clarity",
)

CANONICAL_SELECTION_SCENARIOS: tuple[SelectionScenarioId, ...] = (
    "BALANCED",
    "SECURITY_FIRST",
    "ADOPTION_FIRST",
    "MAINTENANCE_FIRST",
    "ENTERPRISE_COMPLIANCE",
)

ErrorCode = Literal[
    "BAD_REQUEST",
    "INVALID_ECOSYSTEM",
    "PACKAGE_NOT_FOUND",
    "SNAPSHOT_NOT_FOUND",
    "VALIDATION_ERROR",
    "RATE_LIMITED",
    "UPSTREAM_DATA_UNAVAILABLE",
    "INTERNAL_ERROR",
]


def make_surrogate_key(entity_tag: str, *parts: str | None) -> str:
    """Compute deterministic lowercase 64-char SHA-256 surrogate key.

    Null components are encoded as '<NULL>' and literal '|' characters are percent-encoded.
    """
    encoded_parts = ["<NULL>" if p is None else p.replace("|", "%7C") for p in parts]
    preimage = f"{entity_tag}:v1|{'|'.join(encoded_parts)}"
    return hashlib.sha256(preimage.encode("utf-8")).hexdigest()


def make_package_slug(package_name: str) -> str:
    """Convert canonical package name into a URL-safe slug.

    Example: '@angular/core' -> 'at-angular--core'.
    """
    lowered = package_name.strip().lower()
    if lowered.startswith("@"):
        lowered = f"at-{lowered[1:]}"
    return re.sub(r"/", "--", lowered)


class ProvenanceEnvelope(BaseModel):
    """Mandatory 7-column provenance envelope shared across Bronze, Silver, and Gold."""

    model_config = ConfigDict(extra="forbid")

    source_url: str
    fetched_at_utc: datetime
    http_status: int = Field(ge=-1, le=599)
    etag: str | None = None
    payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    pipeline_run_id: UUID
    schema_version: str = SCHEMA_VERSION


class SourceAttributionItem(BaseModel):
    """Upstream source license and retention disclosure."""

    model_config = ConfigDict(extra="forbid")

    source_id: str
    display_name: str
    license: str
    url: str
    window_note: str | None = None


class FreshnessMeta(BaseModel):
    """Dataset freshness, completeness, and caveat metadata."""

    model_config = ConfigDict(extra="forbid")

    snapshot_date: date
    pipeline_run_id: str
    generated_at_utc: datetime
    t0_baseline_date: date
    status: FreshnessStatus
    stale_sources: list[str]
    data_completeness_pct: float = Field(ge=0.0, le=100.0)
    caveats: list[str]


class PaginationMeta(BaseModel):
    """Standard 1-indexed pagination envelope."""

    model_config = ConfigDict(extra="forbid")

    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total_items: int = Field(ge=0)
    total_pages: int = Field(ge=0)


class ApiResponse[T](BaseModel):
    """Unified success response envelope for both static JSON and FastAPI."""

    model_config = ConfigDict(extra="forbid")

    api_version: Literal["1.0.0"] = API_VERSION
    gold_schema_version: str = SCHEMA_VERSION
    freshness: FreshnessMeta
    attribution: list[SourceAttributionItem]
    pagination: PaginationMeta | None = None
    data: T


class ApiErrorDetail(BaseModel):
    """Structured error body."""

    model_config = ConfigDict(extra="forbid")

    code: ErrorCode
    message: str
    details: dict[str, Any] | None = None
    request_id: str
    timestamp_utc: datetime


class ApiErrorEnvelope(BaseModel):
    """Unified error response envelope."""

    model_config = ConfigDict(extra="forbid")

    api_version: Literal["1.0.0"] = API_VERSION
    error: ApiErrorDetail


class HealthPayload(BaseModel):
    """Minimal service health payload (no fabricated metrics)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "degraded"]
    mode: Literal["static", "fastapi"]
    duckdb_version: str | None = None
    duckdb_memory_limit: str | None = None
    schema_version: str = SCHEMA_VERSION
