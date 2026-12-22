-- Migration 002: shared user account schema. Executed by postgres-upgrade
-- with ON_ERROR_STOP and --single-transaction, never by the application role.
SET LOCAL lock_timeout = '10s';
SELECT pg_advisory_xact_lock(2188, 2);

CREATE SCHEMA IF NOT EXISTS ctc_meta;
REVOKE ALL ON SCHEMA ctc_meta FROM PUBLIC, :"app_user";

CREATE TABLE IF NOT EXISTS ctc_meta.schema_migrations (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

SELECT EXISTS (
    SELECT 1 FROM ctc_meta.schema_migrations WHERE version = 2
) AS already_applied
\gset

\if :already_applied
    \echo Migration 002 already applied.
\else
    CREATE TABLE public.users (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        first_name varchar(100) NOT NULL,
        last_name varchar(100) NOT NULL,
        email varchar(254) NOT NULL,
        password_hash text NOT NULL,
        date_of_birth date NOT NULL,
        gender varchar(32) NOT NULL,
        country varchar(100) NOT NULL,
        street varchar(200) NOT NULL,
        street_number varchar(32) NOT NULL,
        profile_image_key varchar(512),
        role varchar(16) NOT NULL DEFAULT 'angler',
        created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT uq_users_email UNIQUE (email),
        CONSTRAINT ck_users_email_normalized CHECK (email = lower(btrim(email))),
        CONSTRAINT ck_users_role CHECK (role IN ('angler', 'author', 'admin'))
    );

    INSERT INTO ctc_meta.schema_migrations (version) VALUES (2);
\endif

REVOKE ALL ON TABLE public.users FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.users TO :"app_user";
