# OpenSource Radar — Ingestion Storage & Retention Decision (Phase 3.2)

- **Status:** Accepted for Phase 3.2
- **Related ADRs:** `ADR-001`, `ADR-006`, `ADR-007`, `ADR-008`

## 1. Decision Summary

1. **Primary Binary/Snapshot Archive (Free, Zero-MacBook Dependency):** **GitHub Releases** (tagged snapshot archives for Raw/Bronze/Parquet/DuckDB/`.xlsx` deliverables when published from CI).
2. **Ephemeral CI Run Evidence:** **GitHub Actions Artifacts** (`14`-day retention for `ingestion-run-evidence` manifests and validation summaries; never treated as permanent storage).
3. **Git-Managed Source & Audit Metadata:** Small JSON manifests or documentation reports only; **never** commit `data/raw/`, `data/bronze/`, or `data/staging/` to `main`.
4. **Optional Object Storage:** **Cloudflare R2** remains strictly optional (zero R2 credentials required for local execution or GitHub Actions CI).
5. **Future Static Demo Delivery:** **Cloudflare Pages** (Phase 3.5+ static JSON marts `< 1 MiB`/file, `< 25 MiB` asset limit).

## 2. Options Evaluated

| Option | Purpose | Cost / Credentials | Permanence | Decision |
|---|---|---|---|---|
| **GitHub Releases** | Versioned Raw/Bronze/DuckDB/`.xlsx` snapshots | Free; uses CI `GITHUB_TOKEN` | Permanent per release tag | **Selected (Primary Archive)** |
| **Cloudflare R2** | Optional S3-compatible object store | Requires Cloudflare account/keys | Permanent | **Optional (Deferred / Non-blocking)** |
| **GitHub Actions Artifacts** | Short-term run logs & manifests | Free; automatic | 14–90 days (ephemeral) | **Selected for Run Evidence Only** |
| **Git `main` branch** | Source code, tests, docs, small configs | Free | Permanent | **Code & Docs Only (Raw/Bronze gitignored)** |
| **Cloudflare Pages** | Public static JSON + Next.js frontend | Free tier, unlimited bandwidth | Permanent per deploy | **Reserved for Phase 3.5 Static Export** |
