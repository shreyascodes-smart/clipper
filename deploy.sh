#!/usr/bin/env bash
# Clippers Tool — one-command deploy (Docker Compose)
# Run from the repo root:  bash deploy.sh
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo "==> Clippers Tool deploy"
echo "==> Root: $ROOT_DIR"

# 1. Ensure backend .env exists
if [ ! -f backend/.env ]; then
  if [ -f .env.example ]; then
    echo "==> backend/.env missing — copying from .env.example (edit it before first run)"
    cp .env.example backend/.env
  else
    echo "ERROR: no .env.example found; create backend/.env manually" >&2
    exit 1
  fi
fi

# 2. Build & start services
echo "==> Building and starting containers (docker compose up --build)"
docker compose up --build -d

echo
echo "==> Deploy complete"
echo "    Frontend: http://localhost:80"
echo "    Backend API: http://localhost:8000"
echo "    Health:     http://localhost:8000/health"
echo
echo "==> Stop:   docker compose down"
echo "==> Logs:   docker compose logs -f"