"""P09 Enterprise Integration Centre (read-only).

Connection profiles reference credentials (env:NAME) and approved endpoint names, never
values. Sync jobs page through the source with a stable (updated_at, id) keyset cursor;
each page, its canonical ingest and the watermark checkpoint commit in ONE transaction.
"""
from alembic import op

revision = "0010_p09"
down_revision = "0009_p08"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE integration_connection (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, source_connection_id uuid NOT NULL, name text NOT NULL,
        provider text NOT NULL CHECK (provider IN ('scripted','servicenow_http')),
        endpoint_ref text, credential_ref text CHECK (credential_ref IS NULL OR credential_ref ~ '^env:[A-Z][A-Z0-9_]{2,63}$'),
        table_name text NOT NULL CHECK (table_name IN ('incident','sn_customerservice_case')),
        fields text[] NOT NULL, page_size int NOT NULL CHECK (page_size BETWEEN 10 AND 500),
        overlap_minutes int NOT NULL DEFAULT 10 CHECK (overlap_minutes BETWEEN 0 AND 1440),
        max_retries int NOT NULL DEFAULT 3 CHECK (max_retries BETWEEN 0 AND 5),
        schedule text NOT NULL DEFAULT 'manual' CHECK (schedule IN ('manual','hourly','daily')),
        scenario text NOT NULL DEFAULT 'normal' CHECK (scenario IN ('normal','late_data','throttle','expired_auth','interrupt')),
        enabled boolean NOT NULL DEFAULT true, version int NOT NULL DEFAULT 1,
        created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, id), UNIQUE (org_id, name),
        FOREIGN KEY (org_id, source_connection_id) REFERENCES source_connection(org_id, id)
    );
    CREATE TABLE sync_job (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, connection_id uuid NOT NULL, job_id uuid,
        state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','running','succeeded','failed','blocked')),
        trigger text NOT NULL DEFAULT 'manual', requested_by uuid REFERENCES principal(id), connection_version int NOT NULL,
        started_at timestamptz, finished_at timestamptz, attempts int NOT NULL DEFAULT 0, pages int NOT NULL DEFAULT 0,
        counts jsonb NOT NULL DEFAULT jsonb_build_object('seen', 0, 'accepted', 0, 'replayed', 0, 'historical', 0, 'conflicting', 0, 'rejected', 0),
        retries int NOT NULL DEFAULT 0, error_code text, error_detail text, watermark_start jsonb, watermark_end jsonb,
        created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (org_id, id),
        FOREIGN KEY (org_id, connection_id) REFERENCES integration_connection(org_id, id)
    );
    CREATE UNIQUE INDEX sync_job_one_active ON sync_job (connection_id) WHERE state IN ('queued','running');
    CREATE TABLE sync_page (
        sync_job_id uuid NOT NULL REFERENCES sync_job(id), page_no int NOT NULL, from_cursor jsonb NOT NULL, to_cursor jsonb NOT NULL,
        rows int NOT NULL, counts jsonb NOT NULL, attempt int NOT NULL, committed_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (sync_job_id, page_no)
    );
    CREATE TABLE source_watermark (
        connection_id uuid PRIMARY KEY REFERENCES integration_connection(id), org_id uuid NOT NULL,
        updated_at timestamptz NOT NULL, tiebreaker text NOT NULL, sync_job_id uuid REFERENCES sync_job(id),
        version int NOT NULL DEFAULT 1, advanced_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE integration_discrepancy (
        id bigserial PRIMARY KEY, org_id uuid NOT NULL, sync_job_id uuid NOT NULL REFERENCES sync_job(id), source_id text,
        kind text NOT NULL CHECK (kind IN ('rejected','conflict_held')), reason text NOT NULL, detail jsonb,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS integration_discrepancy, source_watermark, sync_page, sync_job, integration_connection CASCADE")
