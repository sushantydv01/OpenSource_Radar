"""Connector 1: GitHub REST API repository metadata collector."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from radar.ingest.http_client import HttpOutcome, IngestHttpClient
from radar.ingest.registry import PackageTarget
from radar.ingest.sources.base import ConnectorBatchResult, SourceObservation

GITHUB_API_BASE = "https://api.github.com"


class _GitHubLicense(BaseModel):
    model_config = ConfigDict(extra="ignore")
    key: str | None = None
    name: str | None = None
    spdx_id: str | None = None


class _GitHubOwner(BaseModel):
    model_config = ConfigDict(extra="ignore")
    login: str
    id: int
    type: str


class GitHubRepoPayload(BaseModel):
    """Validated GitHub /repos/{owner}/{repo} contract."""

    model_config = ConfigDict(extra="ignore")

    id: int
    name: str
    full_name: str
    private: bool
    owner: _GitHubOwner
    html_url: str
    description: str | None = None
    fork: bool = False
    homepage: str | None = None
    language: str | None = None
    stargazers_count: int = Field(ge=0)
    watchers_count: int = Field(ge=0)
    forks_count: int = Field(ge=0)
    open_issues_count: int = Field(ge=0)
    size: int | None = Field(default=None, ge=0)
    archived: bool = False
    disabled: bool = False
    default_branch: str
    license: _GitHubLicense | None = None
    topics: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    pushed_at: datetime | None = None


class GitHubConnector:
    """Collect repository-level metadata via GET /repos/{owner}/{repo}."""

    source_id = "github"

    def collect(
        self,
        *,
        client: IngestHttpClient,
        targets: tuple[PackageTarget, ...],
    ) -> ConnectorBatchResult:
        result = ConnectorBatchResult(source=self.source_id)
        seen_repos: set[str] = set()

        for target in targets:
            owner_repo = target.github_owner_repo
            repo_key = owner_repo.lower()
            if repo_key in seen_repos:
                continue
            seen_repos.add(repo_key)

            url = f"{GITHUB_API_BASE}/repos/{owner_repo}"
            fetch = client.request(
                source=self.source_id,
                endpoint_category="repo_core",
                entity_id=owner_repo,
                url=url,
                use_cache=True,
            )

            if fetch.outcome == HttpOutcome.NOT_MODIFIED:
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="repo_core",
                        entity_id=owner_repo,
                        ecosystem=target.ecosystem,
                        fetch_result=fetch,
                        parsed_record=None,
                        notes="HTTP 304 Not Modified; preserved prior Raw payload reference",
                    )
                )
                continue

            if fetch.outcome != HttpOutcome.SUCCESS or fetch.json_data is None:
                err = fetch.error_message or fetch.outcome.value
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="repo_core",
                        entity_id=owner_repo,
                        ecosystem=target.ecosystem,
                        fetch_result=fetch,
                        parsed_record=None,
                        validation_error=err,
                    )
                )
                result.errors.append(f"{owner_repo}: {err}")
                continue

            try:
                model = GitHubRepoPayload.model_validate(fetch.json_data)
            except ValidationError as exc:
                err_msg = f"Schema validation error: {exc}"
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="repo_core",
                        entity_id=owner_repo,
                        ecosystem=target.ecosystem,
                        fetch_result=fetch,
                        parsed_record=None,
                        validation_error=err_msg,
                    )
                )
                result.errors.append(f"{owner_repo}: {err_msg}")
                continue

            license_spdx = (
                model.license.spdx_id
                if model.license
                and model.license.spdx_id
                and model.license.spdx_id != "NOASSERTION"
                else None
            )
            record: dict[str, Any] = {
                "repo_id": model.id,
                "mapped_owner_repo": owner_repo,
                "full_name": model.full_name,
                "owner_login": model.owner.login,
                "owner_type": model.owner.type,
                "description": model.description,
                "visibility": "private" if model.private else "public",
                "is_fork": model.fork,
                "homepage_url": model.homepage or None,
                "primary_language": model.language,
                "stargazers_count": model.stargazers_count,
                "watchers_count": model.watchers_count,
                "forks_count": model.forks_count,
                "open_issues_and_prs_count": model.open_issues_count,
                "repo_size_kb": model.size,
                "is_archived": model.archived,
                "is_disabled": model.disabled,
                "default_branch": model.default_branch,
                "license_spdx": license_spdx,
                "license_name": model.license.name if model.license else None,
                "topics": model.topics,
                "created_at_utc": model.created_at.isoformat(),
                "updated_at_utc": model.updated_at.isoformat(),
                "pushed_at_utc": model.pushed_at.isoformat() if model.pushed_at else None,
                "html_url": model.html_url,
            }
            result.observations.append(
                SourceObservation(
                    source=self.source_id,
                    endpoint_category="repo_core",
                    entity_id=owner_repo,
                    ecosystem=target.ecosystem,
                    fetch_result=fetch,
                    parsed_record=record,
                )
            )

        return result
