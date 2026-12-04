"""Minimal FastAPI scaffold (health probe only; no analytical endpoints implemented yet)."""

from __future__ import annotations

from fastapi import FastAPI

from radar.config.settings import get_settings
from radar.contracts.common import API_VERSION, SCHEMA_VERSION, HealthPayload
from radar.warehouse.duckdb_config import create_bounded_connection, get_duckdb_runtime_settings


def create_app() -> FastAPI:
    """Create minimal FastAPI application with health probe."""
    application = FastAPI(
        title="OpenSource Radar API",
        version=API_VERSION,
        description="Read-only analytical parity API (Phase 3.0 scaffold).",
    )

    @application.get("/api/v1/health", response_model=HealthPayload)
    def health() -> HealthPayload:
        settings = get_settings()
        conn = create_bounded_connection(":memory:", settings=settings)
        try:
            runtime = get_duckdb_runtime_settings(conn)
            version_row = conn.execute("SELECT version()").fetchone()
            duck_ver = str(version_row[0]) if version_row else None
            return HealthPayload(
                status="ok",
                mode="fastapi",
                duckdb_version=duck_ver,
                duckdb_memory_limit=str(runtime.get("memory_limit", settings.duckdb_memory_limit)),
                schema_version=SCHEMA_VERSION,
            )
        finally:
            conn.close()

    return application


app = create_app()
