-- Migration 003: user profile images. Executed by postgres-upgrade
-- with ON_ERROR_STOP and --single-transaction, never by the application role.
SET LOCAL lock_timeout = '10s';
SELECT pg_advisory_xact_lock(2188, 3);

SELECT EXISTS (
    SELECT 1 FROM ctc_meta.schema_migrations WHERE version = 3
) AS already_applied
\gset

\if :already_applied
    \echo Migration 003 already applied.
\else
    CREATE TABLE public.user_profile_images (
        user_id uuid PRIMARY KEY,
        content_type varchar(32) NOT NULL,
        data bytea NOT NULL,
        size_bytes integer NOT NULL,
        updated_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_user_profile_images_user
            FOREIGN KEY (user_id) REFERENCES public.users (id) ON DELETE CASCADE,
        CONSTRAINT ck_user_profile_images_content_type
            CHECK (content_type IN ('image/png', 'image/jpeg', 'image/webp')),
        CONSTRAINT ck_user_profile_images_size
            CHECK (size_bytes > 0 AND size_bytes <= 1048576 AND size_bytes = octet_length(data))
    );

    INSERT INTO ctc_meta.schema_migrations (version) VALUES (3);
\endif

REVOKE ALL ON TABLE public.user_profile_images FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.user_profile_images TO :"app_user";
