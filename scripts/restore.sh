#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/.env}"
BACKUP_IMAGE="${BACKUP_IMAGE:-nginx:1.27-alpine}"

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "Usage: $0 <db-*.dump> [uploads-*.tar.gz]" >&2
  exit 2
fi

DUMP_FILE="$1"
UPLOADS_ARCHIVE="${2:-}"

if [[ ! -f "$DUMP_FILE" ]]; then
  echo "Database dump not found: $DUMP_FILE" >&2
  exit 1
fi
if [[ -n "$UPLOADS_ARCHIVE" && ! -f "$UPLOADS_ARCHIVE" ]]; then
  echo "Uploads archive not found: $UPLOADS_ARCHIVE" >&2
  exit 1
fi
if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing env file: $ENV_FILE" >&2
  exit 1
fi

env_value() {
  local key="$1" default="${2:-}" line
  line="$(grep -E "^${key}=" "$ENV_FILE" | tail -n 1 || true)"
  line="${line#*=}"
  line="${line%$'\r'}"
  if [[ -n "$line" ]]; then
    printf '%s' "$line"
  else
    printf '%s' "$default"
  fi
}

POSTGRES_DB="${POSTGRES_DB:-$(env_value POSTGRES_DB workorder)}"
POSTGRES_USER="${POSTGRES_USER:-$(env_value POSTGRES_USER workorder)}"
PROJECT_NAME="${COMPOSE_PROJECT_NAME:-$(env_value COMPOSE_PROJECT_NAME "$(basename "$ROOT_DIR")")}"
UPLOADS_VOLUME="${UPLOADS_VOLUME:-$(env_value UPLOADS_VOLUME "${PROJECT_NAME}_uploads_data")}"

if ! docker info >/dev/null 2>&1; then
  echo "Cannot access Docker. Run this script as a user with Docker access (for example: sudo ./scripts/restore.sh ...)." >&2
  exit 1
fi

if command -v docker-compose >/dev/null 2>&1; then
  COMPOSE_CMD=(docker-compose)
elif docker compose version >/dev/null 2>&1; then
  COMPOSE_CMD=(docker compose)
else
  echo "Neither docker-compose nor docker compose is available." >&2
  exit 1
fi

echo "This will stop nginx/api, replace database '${POSTGRES_DB}' and overwrite uploads."
read -r -p "Type RESTORE to continue: " confirmation
if [[ "$confirmation" != "RESTORE" ]]; then
  echo "Aborted."
  exit 1
fi

cd "$ROOT_DIR"
restart_services() {
  "${COMPOSE_CMD[@]}" start api nginx >/dev/null 2>&1 || true
}
trap restart_services EXIT

"${COMPOSE_CMD[@]}" stop nginx api

if [[ -n "$UPLOADS_ARCHIVE" ]]; then
  echo "Restoring uploads from $UPLOADS_ARCHIVE..."
  ARCHIVE_DIR="$(cd "$(dirname "$UPLOADS_ARCHIVE")" && pwd)"
  ARCHIVE_NAME="$(basename "$UPLOADS_ARCHIVE")"
  docker run --rm --user 0 \
    -v "${UPLOADS_VOLUME}:/data" \
    -v "${ARCHIVE_DIR}:/backup:ro" \
    "$BACKUP_IMAGE" \
    sh -c "find /data -mindepth 1 -delete && tar -xzf /backup/${ARCHIVE_NAME} -C /data && chown -R 10001:10001 /data"
fi

echo "Restoring database from $DUMP_FILE..."
"${COMPOSE_CMD[@]}" exec -T db pg_restore \
  -U "$POSTGRES_USER" \
  -d "$POSTGRES_DB" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  --single-transaction < "$DUMP_FILE"

echo "Restore completed; restarting api and nginx..."
