"""P02 operational data management.

Source identity = (org, connection namespace, record type, stable source ID) (ADR-04).
Facts are append-only observations; the current projection on source_record only
advances on strictly newer provider versions. Equal-version contradictions are held
for steward review without overriding the accepted projection. Durable jobs carry a
lease and a monotonic fence so an expired owner cannot complete reissued work (ADR-05).
"""
from alembic import op

revision = "0003_p02"
down_revision = "0002_p01"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE job (
        id uuid PRIMARY KEY,
        org_id uuid REFERENCES organization(id),
        kind text NOT NULL,
        input_ref jsonb NOT NULL DEFAULT '{}'::jsonb,
        state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','running','succeeded','failed')),
        lease_owner text,
        lease_until timestamptz,
        fence bigint NOT NULL DEFAULT 0,
        attempt int NOT NULL DEFAULT 0,
        max_attempts int NOT NULL DEFAULT 3,
        not_before timestamptz NOT NULL DEFAULT now(),
        outcome jsonb,
        error text,
        created_by uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        finished_at timestamptz
    );
    CREATE INDEX job_claim ON job (state, not_before) WHERE state IN ('queued','running');

    CREATE TABLE source_connection (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL REFERENCES organization(id),
        namespace text NOT NULL,
        kind text NOT NULL CHECK (kind IN ('upload','servicenow')),
        name text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, namespace), UNIQUE (org_id, id)
    );
    CREATE TABLE import_profile (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        connection_id uuid NOT NULL,
        name text NOT NULL,
        record_type text NOT NULL CHECK (record_type IN ('incident','case','work_item','event')),
        current_version int NOT NULL DEFAULT 1,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, id), UNIQUE (org_id, name),
        FOREIGN KEY (org_id, connection_id) REFERENCES source_connection(org_id, id)
    );
    CREATE TABLE import_profile_version (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        profile_id uuid NOT NULL,
        version int NOT NULL,
        mapping jsonb NOT NULL,
        status_map jsonb NOT NULL DEFAULT '{}'::jsonb,
        priority_map jsonb NOT NULL DEFAULT '{}'::jsonb,
        timezone text NOT NULL DEFAULT 'UTC',
        created_by uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (profile_id, version), UNIQUE (org_id, id),
        FOREIGN KEY (org_id, profile_id) REFERENCES import_profile(org_id, id)
    );
    CREATE TABLE import_batch (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        profile_version_id uuid NOT NULL,
        connection_id uuid NOT NULL,
        record_type text NOT NULL,
        source_kind text NOT NULL DEFAULT 'upload' CHECK (source_kind IN ('upload','connector','seed')),
        filename text,
        cutoff timestamptz NOT NULL,
        digest text NOT NULL,
        row_count int NOT NULL,
        state text NOT NULL DEFAULT 'staged' CHECK (state IN ('staged','committing','committed','failed')),
        preview_version int NOT NULL DEFAULT 1,
        request_key text,
        job_id uuid REFERENCES job(id),
        counts jsonb,
        coverage_from timestamptz,
        created_by uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        committed_at timestamptz,
        UNIQUE (org_id, id),
        FOREIGN KEY (org_id, profile_version_id) REFERENCES import_profile_version(org_id, id),
        FOREIGN KEY (org_id, connection_id) REFERENCES source_connection(org_id, id)
    );
    CREATE UNIQUE INDEX import_batch_request_key ON import_batch (org_id, request_key) WHERE request_key IS NOT NULL;
    CREATE TABLE staged_row (
        batch_id uuid NOT NULL REFERENCES import_batch(id),
        line_ref int NOT NULL,
        raw jsonb NOT NULL,
        mapped jsonb,
        status text NOT NULL CHECK (status IN ('valid','invalid')),
        reason text,
        disposition text,
        record_id uuid,
        PRIMARY KEY (batch_id, line_ref)
    );
    CREATE TABLE source_record (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        connection_id uuid NOT NULL,
        namespace text NOT NULL,
        record_type text NOT NULL CHECK (record_type IN ('incident','case')),
        source_id text NOT NULL,
        offering_id uuid,
        current_observation_id uuid,
        provider_version timestamptz NOT NULL,
        status text NOT NULL,
        status_raw text,
        state_class text NOT NULL CHECK (state_class IN ('open','closed')),
        priority text,
        opened_at timestamptz NOT NULL,
        closed_at timestamptz,
        resolver_team_id uuid,
        resolver_raw text,
        title text,
        category text,
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, namespace, record_type, source_id), UNIQUE (org_id, id),
        FOREIGN KEY (org_id, connection_id) REFERENCES source_connection(org_id, id),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id),
        FOREIGN KEY (org_id, resolver_team_id) REFERENCES team(org_id, id)
    );
    CREATE INDEX source_record_offering ON source_record (org_id, offering_id, record_type, state_class);
    CREATE TABLE record_observation (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        record_id uuid NOT NULL,
        batch_id uuid REFERENCES import_batch(id),
        provider_version timestamptz NOT NULL,
        ingested_at timestamptz NOT NULL DEFAULT now(),
        payload jsonb NOT NULL,
        raw jsonb,
        payload_hash text NOT NULL,
        disposition text NOT NULL CHECK (disposition IN ('accepted','historical','conflict_held')),
        FOREIGN KEY (org_id, record_id) REFERENCES source_record(org_id, id)
    );
    CREATE INDEX record_observation_record ON record_observation (record_id, provider_version);
    CREATE UNIQUE INDEX record_observation_unique ON record_observation (record_id, provider_version, payload_hash);
    CREATE TABLE record_event (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL REFERENCES organization(id),
        connection_id uuid NOT NULL,
        namespace text NOT NULL,
        record_type text NOT NULL,
        source_id text NOT NULL,
        event_key text NOT NULL,
        event_at timestamptz NOT NULL,
        event_type text NOT NULL CHECK (event_type IN ('assignment','status','priority','comment')),
        from_value text,
        to_value text,
        batch_id uuid REFERENCES import_batch(id),
        ingested_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, namespace, record_type, source_id, event_key),
        FOREIGN KEY (org_id, connection_id) REFERENCES source_connection(org_id, id)
    );
    CREATE INDEX record_event_lookup ON record_event (org_id, namespace, record_type, source_id, event_at);
    CREATE TABLE event_coverage (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        connection_id uuid NOT NULL,
        covered tstzrange NOT NULL,
        batch_id uuid REFERENCES import_batch(id),
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (org_id, connection_id) REFERENCES source_connection(org_id, id)
    );
    """)


def downgrade():
    op.execute("""DROP TABLE IF EXISTS event_coverage, record_event, record_observation, source_record, staged_row,
                  import_batch, import_profile_version, import_profile, source_connection, job CASCADE""")
