#!/bin/sh
# Usage: ./dc.sh up -d --wait | ps | logs backend | down   (never use "down -v": it deletes the data)
root="$(cd "$(dirname "$0")/.." && pwd)"
exec docker compose --project-directory "$root/care" -f "$root/care/docker-compose.yaml" -f "$root/care/docker-compose.local.yaml" -f "$root/local/compose.override.yaml" "$@"
