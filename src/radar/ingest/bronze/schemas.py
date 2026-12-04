"""PyArrow schemas for the eight Bronze Parquet datasets (Phase 3.2)."""

from __future__ import annotations

import pyarrow as pa

PROVENANCE_FIELDS: list[pa.Field] = [
    pa.field("source_url", pa.string(), nullable=False),
    pa.field("fetched_at_utc", pa.timestamp("us", tz="UTC"), nullable=False),
    pa.field("http_status", pa.int16(), nullable=False),
    pa.field("etag", pa.string(), nullable=True),
    pa.field("payload_sha256", pa.string(), nullable=False),
    pa.field("pipeline_run_id", pa.string(), nullable=False),
    pa.field("schema_version", pa.string(), nullable=False),
    pa.field("snapshot_type", pa.string(), nullable=False),
    pa.field("dq_status", pa.string(), nullable=False),
]

BRONZE_REPOSITORY_SCHEMA = pa.schema(
    [
        pa.field("bronze_repo_key", pa.string(), nullable=False),
        pa.field("mapped_owner_repo", pa.string(), nullable=False),
        pa.field("repo_id", pa.int64(), nullable=True),
        pa.field("full_name", pa.string(), nullable=True),
        pa.field("owner_login", pa.string(), nullable=True),
        pa.field("owner_type", pa.string(), nullable=True),
        pa.field("description", pa.string(), nullable=True),
        pa.field("visibility", pa.string(), nullable=True),
        pa.field("is_fork", pa.bool_(), nullable=True),
        pa.field("homepage_url", pa.string(), nullable=True),
        pa.field("primary_language", pa.string(), nullable=True),
        pa.field("stargazers_count", pa.int64(), nullable=True),
        pa.field("watchers_count", pa.int64(), nullable=True),
        pa.field("forks_count", pa.int64(), nullable=True),
        pa.field("open_issues_and_prs_count", pa.int64(), nullable=True),
        pa.field("repo_size_kb", pa.int64(), nullable=True),
        pa.field("is_archived", pa.bool_(), nullable=True),
        pa.field("is_disabled", pa.bool_(), nullable=True),
        pa.field("default_branch", pa.string(), nullable=True),
        pa.field("license_spdx", pa.string(), nullable=True),
        pa.field("topics_json", pa.string(), nullable=False),
        pa.field("created_at_utc", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("source_updated_at_utc", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("pushed_at_utc", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("observed_at_utc", pa.timestamp("us", tz="UTC"), nullable=False),
        *PROVENANCE_FIELDS,
    ]
)

BRONZE_PACKAGE_SCHEMA = pa.schema(
    [
        pa.field("bronze_package_key", pa.string(), nullable=False),
        pa.field("ecosystem", pa.string(), nullable=False),
        pa.field("package_name", pa.string(), nullable=False),
        pa.field("canonical_name", pa.string(), nullable=False),
        pa.field("purl", pa.string(), nullable=False),
        pa.field("latest_version", pa.string(), nullable=True),
        pa.field("description", pa.string(), nullable=True),
        pa.field("license_raw", pa.string(), nullable=True),
        pa.field("repository_raw", pa.string(), nullable=True),
        pa.field("homepage_url", pa.string(), nullable=True),
        pa.field("keywords_json", pa.string(), nullable=False),
        pa.field("maintainers_json", pa.string(), nullable=False),
        pa.field("maintainer_count", pa.int32(), nullable=True),
        pa.field("release_count", pa.int32(), nullable=True),
        pa.field("requires_python", pa.string(), nullable=True),
        pa.field("downloads_value", pa.int64(), nullable=True),
        pa.field("downloads_rejected_sentinel", pa.bool_(), nullable=False),
        pa.field("source_updated_at_utc", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("latest_published_at_utc", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("observed_at_utc", pa.timestamp("us", tz="UTC"), nullable=False),
        *PROVENANCE_FIELDS,
    ]
)

BRONZE_PACKAGE_RELEASE_SCHEMA = pa.schema(
    [
        pa.field("bronze_release_key", pa.string(), nullable=False),
        pa.field("ecosystem", pa.string(), nullable=False),
        pa.field("canonical_name", pa.string(), nullable=False),
        pa.field("version", pa.string(), nullable=False),
        pa.field("published_at_utc", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("is_deprecated_or_yanked", pa.bool_(), nullable=False),
        pa.field("observed_at_utc", pa.timestamp("us", tz="UTC"), nullable=False),
        *PROVENANCE_FIELDS,
    ]
)

BRONZE_DEPENDENCY_DECLARATION_SCHEMA = pa.schema(
    [
        pa.field("bronze_decl_key", pa.string(), nullable=False),
        pa.field("ecosystem", pa.string(), nullable=False),
        pa.field("canonical_name", pa.string(), nullable=False),
        pa.field("package_version", pa.string(), nullable=True),
        pa.field("dependency_type", pa.string(), nullable=False),
        pa.field("target_name", pa.string(), nullable=False),
        pa.field("version_spec", pa.string(), nullable=False),
        pa.field("declaration_source", pa.string(), nullable=False),
        pa.field("observed_at_utc", pa.timestamp("us", tz="UTC"), nullable=False),
        *PROVENANCE_FIELDS,
    ]
)

BRONZE_DEPENDENCY_EDGE_SCHEMA = pa.schema(
    [
        pa.field("bronze_edge_key", pa.string(), nullable=False),
        pa.field("ecosystem", pa.string(), nullable=False),
        pa.field("root_package", pa.string(), nullable=False),
        pa.field("root_version", pa.string(), nullable=False),
        pa.field("completeness_state", pa.string(), nullable=False),
        pa.field("graph_truncated", pa.bool_(), nullable=False),
        pa.field("from_node_idx", pa.int32(), nullable=False),
        pa.field("to_node_idx", pa.int32(), nullable=False),
        pa.field("target_name", pa.string(), nullable=True),
        pa.field("target_version", pa.string(), nullable=True),
        pa.field("depth", pa.int16(), nullable=False),
        pa.field("requirement", pa.string(), nullable=True),
        pa.field("observed_at_utc", pa.timestamp("us", tz="UTC"), nullable=False),
        *PROVENANCE_FIELDS,
    ]
)

BRONZE_VULNERABILITY_ADVISORY_SCHEMA = pa.schema(
    [
        pa.field("bronze_advisory_key", pa.string(), nullable=False),
        pa.field("advisory_id", pa.string(), nullable=False),
        pa.field("aliases_json", pa.string(), nullable=False),
        pa.field("affected_packages_json", pa.string(), nullable=False),
        pa.field("severity_label", pa.string(), nullable=False),
        pa.field("severity_vectors_json", pa.string(), nullable=False),
        pa.field("fixed_versions_json", pa.string(), nullable=False),
        pa.field("cwe_ids_json", pa.string(), nullable=False),
        pa.field("references_json", pa.string(), nullable=False),
        pa.field("published_at_utc", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("source_updated_at_utc", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("observed_at_utc", pa.timestamp("us", tz="UTC"), nullable=False),
        *PROVENANCE_FIELDS,
    ]
)

BRONZE_SOURCE_OBSERVATION_SCHEMA = pa.schema(
    [
        pa.field("observation_key", pa.string(), nullable=False),
        pa.field("source", pa.string(), nullable=False),
        pa.field("endpoint_category", pa.string(), nullable=False),
        pa.field("entity_id", pa.string(), nullable=False),
        pa.field("ecosystem", pa.string(), nullable=False),
        pa.field("outcome", pa.string(), nullable=False),
        pa.field("attempts", pa.int16(), nullable=False),
        pa.field("latency_ms", pa.float64(), nullable=False),
        pa.field("raw_file_path", pa.string(), nullable=True),
        pa.field("reused_from_sha256", pa.string(), nullable=True),
        pa.field("observed_at_utc", pa.timestamp("us", tz="UTC"), nullable=False),
        *PROVENANCE_FIELDS,
    ]
)

BRONZE_INGESTION_ERROR_SCHEMA = pa.schema(
    [
        pa.field("error_key", pa.string(), nullable=False),
        pa.field("source", pa.string(), nullable=False),
        pa.field("endpoint_category", pa.string(), nullable=False),
        pa.field("entity_id", pa.string(), nullable=False),
        pa.field("ecosystem", pa.string(), nullable=False),
        pa.field("outcome", pa.string(), nullable=False),
        pa.field("error_message", pa.string(), nullable=False),
        pa.field("observed_at_utc", pa.timestamp("us", tz="UTC"), nullable=False),
        *PROVENANCE_FIELDS,
    ]
)

BRONZE_SCHEMAS: dict[str, pa.Schema] = {
    "bronze_repository": BRONZE_REPOSITORY_SCHEMA,
    "bronze_package": BRONZE_PACKAGE_SCHEMA,
    "bronze_package_release": BRONZE_PACKAGE_RELEASE_SCHEMA,
    "bronze_dependency_declaration": BRONZE_DEPENDENCY_DECLARATION_SCHEMA,
    "bronze_dependency_edge": BRONZE_DEPENDENCY_EDGE_SCHEMA,
    "bronze_vulnerability_advisory": BRONZE_VULNERABILITY_ADVISORY_SCHEMA,
    "bronze_source_observation": BRONZE_SOURCE_OBSERVATION_SCHEMA,
    "bronze_ingestion_error": BRONZE_INGESTION_ERROR_SCHEMA,
}
