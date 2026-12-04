"""Application settings with hardware-bounded defaults for 8 GB Apple M3."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class RadarSettings(BaseSettings):
    """Centralized, non-secret runtime settings loaded from environment."""

    model_config = SettingsConfigDict(
        env_prefix="OSR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["development", "ci", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # DuckDB 8 GB Apple M3 resource guardrails (ADR-010)
    duckdb_memory_limit: str = Field(default="1GB", pattern=r"^\d+(MB|GB)$")
    duckdb_threads: int = Field(default=4, ge=1, le=8)
    duckdb_preserve_insertion_order: bool = False
    duckdb_temp_directory: Path = Path("/tmp/osr_duckdb_spill")  # noqa: S108

    data_dir: Path = Path("./data")

    @field_validator("duckdb_memory_limit")
    @classmethod
    def validate_memory_ceiling(cls, value: str) -> str:
        """Enforce documented <= 1 GB DuckDB memory limit."""
        if value.endswith("GB"):
            gb = int(value[:-2])
            if gb > 1:
                raise ValueError("duckdb_memory_limit must not exceed 1GB")
        elif value.endswith("MB"):
            mb = int(value[:-2])
            if mb < 64 or mb > 1024:
                raise ValueError("duckdb_memory_limit in MB must be between 64MB and 1024MB")
        return value


@lru_cache(maxsize=1)
def get_settings() -> RadarSettings:
    """Return cached runtime settings instance."""
    return RadarSettings()
