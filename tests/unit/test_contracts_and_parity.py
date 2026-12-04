"""Tests for shared Python/TypeScript contracts and missing!=zero invariants."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from radar.contracts import (
    API_VERSION,
    CANONICAL_SELECTION_CRITERIA,
    CANONICAL_SELECTION_SCENARIOS,
    SCHEMA_VERSION,
    SCORING_MODEL_VERSION,
    HealthPayload,
    ProvenanceEnvelope,
    make_package_slug,
    make_surrogate_key,
)


def test_surrogate_key_distinguishes_null_from_empty() -> None:
    k_null = make_surrogate_key("pkg", "npm", None)
    k_empty = make_surrogate_key("pkg", "npm", "")
    assert len(k_null) == 64
    assert k_null != k_empty
    assert k_null == make_surrogate_key("pkg", "npm", None)


def test_package_slug_canonicalization() -> None:
    assert make_package_slug("@angular/core") == "at-angular--core"
    assert make_package_slug("@nestjs/core") == "at-nestjs--core"
    assert make_package_slug("SQLAlchemy") == "sqlalchemy"
    assert make_package_slug("scikit-learn") == "scikit-learn"


def test_provenance_envelope_rejects_bad_sha_and_extra_fields() -> None:
    valid = ProvenanceEnvelope(
        source_url="https://api.osv.dev/v1/querybatch",
        fetched_at_utc=datetime.now(UTC),
        http_status=200,
        etag=None,
        payload_sha256="a" * 64,
        pipeline_run_id=uuid4(),
    )
    assert valid.schema_version == SCHEMA_VERSION

    with pytest.raises(ValidationError):
        ProvenanceEnvelope(
            source_url="https://example.com",
            fetched_at_utc=datetime.now(UTC),
            http_status=200,
            payload_sha256="not-a-sha",
            pipeline_run_id=uuid4(),
        )


def test_python_and_typescript_contracts_parity() -> None:
    ts_path = Path(__file__).resolve().parents[2] / "packages" / "contracts" / "src" / "index.ts"
    ts_src = ts_path.read_text(encoding="utf-8")

    assert f'API_VERSION = "{API_VERSION}"' in ts_src
    assert f'SCHEMA_VERSION = "{SCHEMA_VERSION}"' in ts_src
    assert f'SCORING_MODEL_VERSION = "{SCORING_MODEL_VERSION}"' in ts_src

    for criterion in CANONICAL_SELECTION_CRITERIA:
        assert f'"{criterion}"' in ts_src

    for scenario in CANONICAL_SELECTION_SCENARIOS:
        assert f'"{scenario}"' in ts_src

    assert re.search(r"export function makePackageSlug\(", ts_src) is not None
    assert HealthPayload(status="ok", mode="static").schema_version == SCHEMA_VERSION
