#!/bin/bash
# Nexus — start the API server
# Usage: ./start.sh [--seed]
#
# Environment:
#   NEXUS_DATABASE_URL   default: sqlite:///./nexus.db
#   NEXUS_SECRET_KEY     REQUIRED in production (set a real secret)
#   NEXUS_HOST           default: 100.64.0.1 (Tailscale IP)
#   NEXUS_PORT           default: 8900

set -euo pipefail

NEXUS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${NEXUS_DIR}/.venv"

if [[ ! -f "${VENV}/bin/python" ]]; then
    echo "ERROR: venv not found. Run: python3 -m venv ${VENV} && ${VENV}/bin/pip install -r requirements.txt"
    exit 1
fi

# Source .env if present
if [[ -f "${NEXUS_DIR}/.env" ]]; then
    set -a
    source "${NEXUS_DIR}/.env"
    set +a
fi

export PYTHONPATH="${NEXUS_DIR}/.."

# Seed initial accounts if requested
if [[ "${1:-}" == "--seed" ]]; then
    echo "Seeding initial accounts..."
    "${VENV}/bin/python" -m nexus.seed
fi

HOST="${NEXUS_HOST:-100.64.0.1}"
PORT="${NEXUS_PORT:-8900}"

echo "Starting Nexus on ${HOST}:${PORT}"
exec "${VENV}/bin/python" -m uvicorn nexus.main:app \
    --host "${HOST}" \
    --port "${PORT}" \
    --log-level info
