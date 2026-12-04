"""Common connector interface and structured observation models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from radar.ingest.http_client import HttpFetchResult, IngestHttpClient
from radar.ingest.registry import PackageTarget


@dataclass(frozen=True)
class SourceObservation:
    """One upstream HTTP observation paired with normalized structured payload."""

    source: str
    endpoint_category: str
    entity_id: str
    ecosystem: str
    fetch_result: HttpFetchResult
    parsed_record: dict[str, Any] | None = None
    validation_error: str | None = None
    notes: str | None = None


@dataclass
class ConnectorBatchResult:
    """Aggregate output returned by a single source connector run."""

    source: str
    observations: list[SourceObservation] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def attempted_count(self) -> int:
        return len(self.observations)

    @property
    def success_count(self) -> int:
        return sum(
            1
            for o in self.observations
            if o.fetch_result.outcome.value in {"SUCCESS", "NOT_MODIFIED"}
            and o.validation_error is None
        )

    @property
    def failed_count(self) -> int:
        return self.attempted_count - self.success_count


class SourceConnector(Protocol):
    """Protocol implemented by all five Phase 3.2 source connectors."""

    source_id: str

    def collect(
        self,
        *,
        client: IngestHttpClient,
        targets: tuple[PackageTarget, ...],
    ) -> ConnectorBatchResult:
        """Collect metadata for the selected targets."""
        ...
