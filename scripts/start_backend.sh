#!/usr/bin/env bash
set -euo pipefail

echo "[twiggy-genie] Verifying or fetching official competition dataset..."
python3 scripts/download_dataset.py

echo "[twiggy-genie] Running Alembic migrations..."
alembic upgrade head

echo "[twiggy-genie] Running idempotent dataset seed..."
python3 scripts/seed.py

echo "[twiggy-genie] Starting FastAPI + Remote MCP server on 0.0.0.0:${PORT:-8000}..."
exec uvicorn backend.app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips="*"
