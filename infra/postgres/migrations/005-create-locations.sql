-- Migration 005: fishing locations.
SET LOCAL lock_timeout = '10s';
SELECT pg_advisory_xact_lock(2188, 5);

SELECT EXISTS (
    SELECT 1 FROM ctc_meta.schema_migrations WHERE version = 5
) AS already_applied
\gset

\if :already_applied
    \echo Migration 005 already applied.
\else
    CREATE TABLE public.locations (
        id UUID DEFAULT gen_random_uuid() NOT NULL,
        author_id UUID NOT NULL,
        name VARCHAR(160) NOT NULL,
        latitude DOUBLE PRECISION NOT NULL,
        longitude DOUBLE PRECISION NOT NULL,
        water_type VARCHAR(60) NOT NULL,
        target_fish VARCHAR(80)[] NOT NULL,
        season VARCHAR(100) NOT NULL,
        time_of_day VARCHAR(100) NOT NULL,
        duration_minutes INTEGER NOT NULL,
        difficulty VARCHAR(16) NOT NULL,
        angler_count INTEGER NOT NULL,
        equipment TEXT NOT NULL,
        bait TEXT NOT NULL,
        technique TEXT NOT NULL,
        image_key VARCHAR(512),
        tags VARCHAR(80)[] DEFAULT '{}' NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT ck_locations_latitude CHECK (latitude BETWEEN -90 AND 90),
        CONSTRAINT ck_locations_longitude CHECK (longitude BETWEEN -180 AND 180),
        CONSTRAINT ck_locations_name CHECK (btrim(name) <> ''),
        CONSTRAINT ck_locations_fish CHECK (cardinality(target_fish) > 0),
        CONSTRAINT ck_locations_duration CHECK (duration_minutes > 0),
        CONSTRAINT ck_locations_anglers CHECK (angler_count > 0),
        CONSTRAINT ck_locations_difficulty CHECK (difficulty IN ('beginner', 'intermediate', 'advanced')),
        FOREIGN KEY(author_id) REFERENCES public.users (id) ON DELETE CASCADE
    );

    CREATE INDEX ix_public_locations_author_id ON public.locations (author_id);

    INSERT INTO ctc_meta.schema_migrations (version) VALUES (5);
\endif

REVOKE ALL ON TABLE public.locations FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.locations TO :"app_user";
