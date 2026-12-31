#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/.env}"
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
BACKUP_IMAGE="${BACKUP_IMAGE:-nginx:1.27-alpine}"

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
  echo "Cannot access Docker. Run this script as a user with Docker access (for example: sudo ./scripts/backup.sh)." >&2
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

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

STAMP="$(date -u +%Y%m%d-%H%M%S)"
DB_FILE="$BACKUP_DIR/db-${STAMP}.dump"
UPLOADS_FILE="$BACKUP_DIR/uploads-${STAMP}.tar.gz"
MANIFEST_FILE="$BACKUP_DIR/manifest-${STAMP}.txt"

cleanup_on_error() {
  rm -f "$DB_FILE" "$UPLOADS_FILE" "$MANIFEST_FILE"
}
trap cleanup_on_error ERR

echo "Backing up PostgreSQL database ${POSTGRES_DB}..."
cd "$ROOT_DIR"
"${COMPOSE_CMD[@]}" exec -T db pg_dump \
  -U "$POSTGRES_USER" \
  -d "$POSTGRES_DB" \
  --format=custom \
  --no-owner \
  --no-privileges > "$DB_FILE"
if [[ ! -s "$DB_FILE" ]]; then
  echo "Database dump is empty." >&2
  exit 1
fi

echo "Backing up uploads volume ${UPLOADS_VOLUME}..."
docker run --rm --user 0 \
  -v "${UPLOADS_VOLUME}:/data:ro" \
  -v "${BACKUP_DIR}:/backup" \
  "$BACKUP_IMAGE" \
  tar -czf "/backup/uploads-${STAMP}.tar.gz" -C /data .

{
  echo "created_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "database=${POSTGRES_DB}"
  sha256sum "$DB_FILE" "$UPLOADS_FILE"
} > "$MANIFEST_FILE"

find "$BACKUP_DIR" -maxdepth 1 -type f \
  \( -name 'db-*.dump' -o -name 'uploads-*.tar.gz' -o -name 'manifest-*.txt' \) \
  -mtime "+${RETENTION_DAYS}" -delete

trap - ERR
chmod 600 "$DB_FILE" "$UPLOADS_FILE" "$MANIFEST_FILE"
echo "Backup completed:"
echo "  $DB_FILE"
echo "  $UPLOADS_FILE"
echo "  $MANIFEST_FILE"
