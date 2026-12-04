"""Unit tests for hardware-bounded configuration and logging."""

from __future__ import annotations

import logging

import pytest
from pydantic import ValidationError

from radar.config import RadarSettings, configure_logging


def test_default_settings_respect_m3_8gb_bounds() -> None:
    settings = RadarSettings()
    assert settings.duckdb_memory_limit == "1GB"
    assert settings.duckdb_threads == 4
    assert settings.duckdb_preserve_insertion_order is False


def test_rejects_duckdb_memory_above_1gb() -> None:
    with pytest.raises(ValidationError, match="must not exceed 1GB"):
        RadarSettings(duckdb_memory_limit="2GB")


def test_configure_logging_sets_utc_handler() -> None:
    configure_logging("DEBUG")
    root = logging.getLogger()
    assert root.level == logging.DEBUG
    assert len(root.handlers) == 1
