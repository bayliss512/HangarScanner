#!/usr/bin/env bash
# Rebuild and restart after new code arrives in this checkout.
set -euo pipefail
cd "$(dirname "$0")"
docker compose up -d --build
docker image prune -f >/dev/null
docker compose ps
