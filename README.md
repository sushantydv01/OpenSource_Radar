# OpenSource Radar

**Technology Portfolio, Adoption & Dependency Risk Intelligence Platform**

OpenSource Radar is a deterministic, read-only open-source intelligence platform combining public API ingestion, historical snapshot collection, DuckDB/Parquet SQL analytics, explainable dependency and security exposure modeling, formula-driven Excel modeling, and an interactive static-first web dashboard—operating strictly without AI/LLM APIs, paid APIs, or mandatory personal credentials.

## Current Project Phase

- **Phase 1 — Data Feasibility Research:** Complete ([PHASE1_FINAL_REPORT.md](docs/research/phase-1/PHASE1_FINAL_REPORT.md))
- **Phase 2 — Architecture Design & Technical Contracts:** Complete & Reconciled ([PHASE2_FINAL_REPORT.md](docs/architecture/phase-2/PHASE2_FINAL_REPORT.md), [PHASE2_FINAL_RECONCILIATION.md](docs/architecture/phase-2/PHASE2_FINAL_RECONCILIATION.md))
- **Phase 3.0 — Project Scaffold:** Complete (Python 3.12 `uv` + Next.js static export + shared contracts + bounded DuckDB + PR CI)
- **Phase 3.1 — Live GitHub API Verification:** Complete ([PHASE3_1_GITHUB_LIVE_VERIFICATION.md](docs/research/phase-3/PHASE3_1_GITHUB_LIVE_VERIFICATION.md))
- **Phase 3.2 — Production Ingestion & Raw/Bronze Pipeline:** Complete ([PHASE3_2_EXECUTION_REPORT.md](docs/architecture/phase-3/PHASE3_2_EXECUTION_REPORT.md))
- **Live Project Status:** [PROJECT_STATE.md](PROJECT_STATE.md)

## Quick Start

See [docs/development/GETTING_STARTED.md](docs/development/GETTING_STARTED.md) for full instructions.

```bash
cp .env.example .env
make setup-py
make setup-web
make check
make build-web
```
