#!/usr/bin/env bash

set -euo pipefail

: "${POSTGRES_USER:?Missing admin user}"
: "${POSTGRES_DB:?Missing database name}"
: "${CTC_POSTGRES_APP_USER:?Missing app user}"

if [[ "$POSTGRES_USER" == "$CTC_POSTGRES_APP_USER" ]]; then
    echo "Database roles must be separate." >&2
    exit 1
fi

secret="/run/secrets/postgres_admin_password"

if [[ ! -r "$secret" ]]; then
    echo "Administrative secret is not readable." >&2
    exit 1
fi

if [[ "$(wc -c < "$secret")" -ne 64 ]] ||
   ! grep -Eq '^[0-9a-f]{64}$' "$secret"; then
    echo "Invalid administrative secret format." >&2
    exit 1
fi

run_migration() {
    local migration_file="$1"

    PGPASSWORD="$(cat "$secret")" \
    PGCONNECT_TIMEOUT=5 \
    psql -X -w \
        --host postgres \
        --port 5432 \
        --username "$POSTGRES_USER" \
        --dbname "$POSTGRES_DB" \
        --set=ON_ERROR_STOP=1 \
        --set=app_user="$CTC_POSTGRES_APP_USER" \
        --set=db_name="$POSTGRES_DB" \
        --single-transaction \
        --file="$migration_file"
}

echo "Applying PostgreSQL security migration 001."
run_migration /usr/local/share/ctc/001-harden-app-role.sql

echo "Applying PostgreSQL schema migration 002."
run_migration /usr/local/share/ctc/002-create-users.sql

echo "Applying PostgreSQL schema migration 003."
run_migration /usr/local/share/ctc/003-create-user-profile-images.sql

echo "Applying PostgreSQL schema migration 004."
run_migration /usr/local/share/ctc/004-create-author-requests.sql

echo "Applying PostgreSQL schema migration 005."
run_migration /usr/local/share/ctc/005-create-locations.sql

echo "Applying PostgreSQL schema migration 006."
run_migration /usr/local/share/ctc/006-location-images.sql

echo "PostgreSQL migrations completed."
