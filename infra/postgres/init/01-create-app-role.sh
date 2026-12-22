#!/usr/bin/env bash

(
    set -euo pipefail

    : "${POSTGRES_USER:?Missing admin user}"
    : "${POSTGRES_DB:?Missing database name}"
    : "${CTC_POSTGRES_APP_USER:?Missing app user}"

    if [[ "$CTC_POSTGRES_APP_USER" == "$POSTGRES_USER" ]]; then
        echo "Database roles must be separate." >&2
        exit 1
    fi

    secret="/run/secrets/postgres_app_password"

    if [[ ! -r "$secret" ]]; then
        echo "Application secret is not readable." >&2
        exit 1
    fi

    if [[ "$(wc -c < "$secret")" -ne 64 ]] ||
       ! grep -Eq '^[0-9a-f]{64}$' "$secret"; then
        echo "Invalid application secret format." >&2
        exit 1
    fi

    psql -X \
        --username "$POSTGRES_USER" \
        --dbname "$POSTGRES_DB" \
        --set=ON_ERROR_STOP=1 \
        --set=app_user="$CTC_POSTGRES_APP_USER" \
        --set=db_name="$POSTGRES_DB" <<'SQL'
\set app_password `cat /run/secrets/postgres_app_password`

BEGIN;

SET password_encryption = 'scram-sha-256';

CREATE ROLE :"app_user" WITH
    LOGIN
    PASSWORD :'app_password'
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOREPLICATION
    NOBYPASSRLS;

\unset app_password

REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db_name" TO :"app_user";

REVOKE ALL ON SCHEMA public FROM PUBLIC;
-- Restrict application schema privileges.
REVOKE CREATE ON SCHEMA public FROM :"app_user";
GRANT USAGE ON SCHEMA public TO :"app_user";

-- Restrict access to PostgreSQL maintenance databases.
REVOKE CONNECT, TEMPORARY ON DATABASE postgres, template1 FROM PUBLIC;

-- Set application-specific session limits.
ALTER ROLE :"app_user" IN DATABASE :"db_name"
    SET statement_timeout = '10s';

ALTER ROLE :"app_user" IN DATABASE :"db_name"
    SET lock_timeout = '3s';

ALTER ROLE :"app_user" IN DATABASE :"db_name"
    SET idle_in_transaction_session_timeout = '30s';

COMMIT;
SQL

    echo "Application database role initialized successfully."
)
