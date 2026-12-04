.PHONY: help setup-py setup-web lint-py typecheck-py test-py lint-web typecheck-web test-web build-web check-secrets check

help:
	@echo "OpenSource Radar — Phase 3.0 Developer Commands"
	@echo "  make setup-py      Install Python 3.12 dependencies via uv"
	@echo "  make setup-web     Install Next.js dependencies via npm"
	@echo "  make check         Run Python + Frontend lint, typecheck, tests, and secret scan"
	@echo "  make build-web     Build static Next.js export (NODE_OPTIONS=1024MB)"

setup-py:
	uv sync --python 3.12

setup-web:
	cd apps/web && npm ci

lint-py:
	uv run ruff check src tests scripts
	uv run ruff format --check src tests scripts

typecheck-py:
	uv run mypy src

test-py:
	uv run pytest

lint-web:
	cd apps/web && npm run lint

typecheck-web:
	cd apps/web && npm run typecheck

test-web:
	cd apps/web && npm test

build-web:
	cd apps/web && NODE_OPTIONS="--max-old-space-size=1024" NEXT_PUBLIC_API_MODE=static npm run build

check-secrets:
	python3 scripts/check_secrets.py

check: lint-py typecheck-py test-py lint-web typecheck-web test-web check-secrets
