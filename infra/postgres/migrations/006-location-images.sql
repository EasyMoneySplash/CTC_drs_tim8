-- Migration 006: fishing locations.
SET LOCAL lock_timeout = '10s';
SELECT pg_advisory_xact_lock(2188, 6);

SELECT EXISTS (
    SELECT 1 FROM ctc_meta.schema_migrations WHERE version = 6
) AS already_applied
\gset

\if :already_applied
    \echo Migration 006 already applied.
\else
    ALTER TABLE public.locations
        ADD COLUMN image_data bytea,
        ADD COLUMN image_type varchar(16),
        ADD CONSTRAINT ck_location_image CHECK (
            (image_data IS NULL AND image_type IS NULL AND image_key IS NULL)
            OR (image_data IS NOT NULL AND image_type IS NOT NULL AND image_key IS NOT NULL
                AND octet_length(image_data) BETWEEN 1 AND 1048576
                AND image_type IN ('image/jpeg','image/png','image/webp'))
        );
    INSERT INTO ctc_meta.schema_migrations (version) VALUES (6);
\endif
