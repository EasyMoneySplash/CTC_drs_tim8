-- Migration 004: author role requests. Executed by postgres-upgrade
-- with ON_ERROR_STOP and --single-transaction, never by the application role.
SET LOCAL lock_timeout = '10s';
SELECT pg_advisory_xact_lock(2188, 4);

SELECT EXISTS (
    SELECT 1 FROM ctc_meta.schema_migrations WHERE version = 4
) AS already_applied
\gset

\if :already_applied
    \echo Migration 004 already applied.
\else
    CREATE TABLE public.author_requests (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id uuid NOT NULL,
        status varchar(16) NOT NULL DEFAULT 'pending',
        rejection_reason text,
        decided_by uuid,
        created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
        decided_at timestamptz,
        CONSTRAINT fk_author_requests_user
            FOREIGN KEY (user_id) REFERENCES public.users (id) ON DELETE CASCADE,
        CONSTRAINT fk_author_requests_decided_by
            FOREIGN KEY (decided_by) REFERENCES public.users (id) ON DELETE SET NULL,
        CONSTRAINT ck_author_requests_status
            CHECK (status IN ('pending', 'approved', 'rejected')),
        CONSTRAINT ck_author_requests_decision CHECK (
            (status = 'pending' AND decided_at IS NULL AND rejection_reason IS NULL)
            OR (status = 'approved' AND decided_at IS NOT NULL AND rejection_reason IS NULL)
            OR (
                status = 'rejected'
                AND decided_at IS NOT NULL
                AND rejection_reason IS NOT NULL
                AND char_length(btrim(rejection_reason)) BETWEEN 1 AND 1000
            )
        )
    );

    CREATE UNIQUE INDEX uq_author_requests_pending_user
        ON public.author_requests (user_id)
        WHERE status = 'pending';

    CREATE INDEX ix_author_requests_status_created
        ON public.author_requests (status, created_at);

    INSERT INTO ctc_meta.schema_migrations (version) VALUES (4);
\endif

REVOKE ALL ON TABLE public.author_requests FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.author_requests TO :"app_user";
