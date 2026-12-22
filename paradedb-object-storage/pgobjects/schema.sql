-- Object storage whose source of truth is Postgres.
-- Rows in storage.objects are the truth; blob files are content-addressed
-- (named by SHA-256) and only exist to hold bytes that some row points to.
CREATE SCHEMA IF NOT EXISTS storage;

CREATE TABLE IF NOT EXISTS storage.buckets (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       text NOT NULL UNIQUE
               CHECK (name ~ '^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$'),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS storage.objects (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    bucket_id    bigint NOT NULL REFERENCES storage.buckets (id) ON DELETE RESTRICT,
    key          text NOT NULL CHECK (length(key) BETWEEN 1 AND 1024),
    size         bigint NOT NULL CHECK (size >= 0),
    sha256       text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    content_type text NOT NULL DEFAULT 'application/octet-stream',
    metadata     jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (bucket_id, key)
);

-- GC asks "is any row still using this blob?"
CREATE INDEX IF NOT EXISTS objects_sha256_idx ON storage.objects (sha256);
