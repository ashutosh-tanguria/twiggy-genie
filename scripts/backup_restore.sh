#!/usr/bin/env bash
# Reproducible PostgreSQL Backup, Isolated Restore & Integrity Verification
# NEVER overwrites or modifies the active `public` schema or production tables.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${ROOT_DIR}/backups"
mkdir -p "${BACKUP_DIR}"

if [[ -f "${ROOT_DIR}/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

RAW_URL="${DATABASE_URL:-}"
if [[ -z "${RAW_URL}" ]]; then
  echo "ERROR: DATABASE_URL is not set." >&2
  exit 2
fi

PG_URL="${RAW_URL/postgresql+psycopg:\/\//postgresql:\/\/}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DUMP_FILE="${BACKUP_DIR}/twiggy_${STAMP}.dump"

echo "[1/4] Creating PostgreSQL custom-format backup -> ${DUMP_FILE}"
pg_dump --format=custom --no-owner --no-acl --file="${DUMP_FILE}" "${PG_URL}"
ls -lh "${DUMP_FILE}"

if [[ "${VERIFY_RESTORE:-0}" != "1" ]]; then
  echo "Backup created cleanly. Set VERIFY_RESTORE=1 to test isolated restoration."
  exit 0
fi

# Try isolated database restore first; if DB role is least-privilege (no CREATEDB),
# verify restoration into an isolated temporary schema without touching `public`.
BASE_URL="${PG_URL%/*}"
ADMIN_URL="${BASE_URL}/postgres"
TEST_ID="twiggy_restore_${STAMP,,}"

if psql "${ADMIN_URL}" -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"${TEST_ID}\";" >/dev/null 2>&1; then
  TEST_URL="${BASE_URL}/${TEST_ID}"
  cleanup_db() {
    psql "${ADMIN_URL}" -c "DROP DATABASE IF EXISTS \"${TEST_ID}\" WITH (FORCE);" >/dev/null 2>&1 || true
  }
  trap cleanup_db EXIT
  echo "[2/4] Created isolated verification database: ${TEST_ID}"
  echo "[3/4] Restoring backup into isolated database..."
  pg_restore --no-owner --no-acl --dbname="${TEST_URL}" "${DUMP_FILE}"
  echo "[4/4] Verifying restored catalogue, Alembic revision, and row integrity..."
  psql "${TEST_URL}" -v ON_ERROR_STOP=1 -t -A -c "
  SELECT 'restaurants=' || count(*) FROM restaurants
  UNION ALL SELECT 'dishes=' || count(*) FROM dishes
  UNION ALL SELECT 'alembic_version=' || version_num FROM alembic_version
  UNION ALL SELECT 'users=' || count(*) FROM users
  UNION ALL SELECT 'orders=' || count(*) FROM orders;
  "
  echo "BACKUP & ISOLATED DATABASE RESTORE VERIFICATION PASSED (active database untouched)."
else
  echo "[2/4] Least-privilege DB role detected (no CREATEDB) — restoring into isolated schema: ${TEST_ID}"
  SQL_TMP="${BACKUP_DIR}/${TEST_ID}.sql"
  cleanup_schema() {
    rm -f "${SQL_TMP}"
    psql "${PG_URL}" -c "DROP SCHEMA IF EXISTS \"${TEST_ID}\" CASCADE;" >/dev/null 2>&1 || true
  }
  trap cleanup_schema EXIT

  psql "${PG_URL}" -v ON_ERROR_STOP=1 -c "CREATE SCHEMA \"${TEST_ID}\";" >/dev/null
  echo "[3/4] Converting custom dump to isolated schema SQL & restoring..."
  pg_restore --no-owner --no-acl --file="${SQL_TMP}" "${DUMP_FILE}"
  # Redirect public schema references to isolated verification schema ONLY inside temp SQL
  python3 -c "
from pathlib import Path
p = Path('${SQL_TMP}')
txt = p.read_text(encoding='utf-8')
txt = txt.replace('SET transaction_timeout = 0;\n', '')
txt = txt.replace('SELECT pg_catalog.set_config(\'search_path\', \'\', false);', 'SET search_path TO \"${TEST_ID}\";')
txt = txt.replace('public.', '\"${TEST_ID}\".')
p.write_text(txt, encoding='utf-8')
"
  psql "${PG_URL}" -v ON_ERROR_STOP=1 -f "${SQL_TMP}" >/dev/null
  echo "[4/4] Verifying restored catalogue, Alembic revision, and row integrity in isolated schema..."
  psql "${PG_URL}" -v ON_ERROR_STOP=1 -t -A -c "
  SELECT 'restaurants=' || count(*) FROM \"${TEST_ID}\".restaurants
  UNION ALL SELECT 'dishes=' || count(*) FROM \"${TEST_ID}\".dishes
  UNION ALL SELECT 'alembic_version=' || version_num FROM \"${TEST_ID}\".alembic_version
  UNION ALL SELECT 'users=' || count(*) FROM \"${TEST_ID}\".users
  UNION ALL SELECT 'orders=' || count(*) FROM \"${TEST_ID}\".orders;
  "
  echo "BACKUP & ISOLATED SCHEMA RESTORE VERIFICATION PASSED (active public schema untouched)."
fi
