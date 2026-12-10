#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
uv sync --locked --python 3.12
npm --prefix frontend ci --no-audit --no-fund
npm --prefix frontend run build
uv run --locked alembic -c backend/alembic.ini upgrade head
cd backend
exec uv run --locked python -m app.main
