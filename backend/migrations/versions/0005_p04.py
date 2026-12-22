"""P04 Agentic Investigation Centre.

Server-configured agent profiles (secret *references* only), fenced investigation
runs, an audit of every tool call, the evidence each run actually read, and
findings with append-only revisions that stay draft until a human reviews them.
"""
from alembic import op

revision = "0005_p04"
down_revision = "0004_p03"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE agent_profile (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL REFERENCES organization(id),
        key text NOT NULL,
        environment text NOT NULL DEFAULT 'local-synthetic',
        version int NOT NULL DEFAULT 1,
        provider text NOT NULL,
        model text NOT NULL,
        endpoint_ref text,
        secret_ref text,
        limits jsonb NOT NULL,
        config jsonb NOT NULL DEFAULT '{}'::jsonb,
        enabled boolean NOT NULL DEFAULT false,
        is_default boolean NOT NULL DEFAULT false,
        note text,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, key), UNIQUE (org_id, id),
        CHECK (secret_ref IS NULL OR secret_ref ~ '^env:[A-Z][A-Z0-9_]{2,63}$')
    );
    CREATE TABLE investigation_run (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        offering_id uuid NOT NULL,
        signal_kind text,
        question text NOT NULL,
        cutoff timestamptz NOT NULL,
        policy_id uuid NOT NULL,
        definition_version text NOT NULL,
        profile_id uuid NOT NULL,
        profile_version int NOT NULL,
        state text NOT NULL DEFAULT 'queued'
            CHECK (state IN ('queued','running','draft_ready','failed','blocked')),
        failure_code text,
        failure_detail text,
        job_id uuid REFERENCES job(id),
        usage jsonb NOT NULL DEFAULT '{}'::jsonb,
        diagnostics jsonb NOT NULL DEFAULT '{}'::jsonb,
        baseline jsonb,
        requested_by uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        finished_at timestamptz,
        UNIQUE (org_id, id),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id),
        FOREIGN KEY (org_id, profile_id) REFERENCES agent_profile(org_id, id),
        FOREIGN KEY (org_id, policy_id) REFERENCES measurement_policy(org_id, id)
    );
    CREATE INDEX investigation_run_org ON investigation_run (org_id, created_at DESC);
    CREATE TABLE tool_audit (
        id bigserial PRIMARY KEY,
        org_id uuid NOT NULL,
        run_id uuid NOT NULL,
        fence bigint NOT NULL,
        step int NOT NULL,
        tool text NOT NULL,
        args_digest text NOT NULL,
        args_summary jsonb NOT NULL,
        outcome text NOT NULL CHECK (outcome IN ('ok','denied','invalid','error')),
        detail text,
        result_count int,
        at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (org_id, run_id) REFERENCES investigation_run(org_id, id)
    );
    CREATE TABLE evidence_ref (
        run_id uuid NOT NULL,
        org_id uuid NOT NULL,
        record_id uuid NOT NULL,
        provider_version timestamptz NOT NULL,
        source_key text NOT NULL,
        selected_by text NOT NULL,
        PRIMARY KEY (run_id, record_id),
        FOREIGN KEY (org_id, run_id) REFERENCES investigation_run(org_id, id),
        FOREIGN KEY (org_id, record_id) REFERENCES source_record(org_id, id)
    );
    CREATE TABLE finding (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        run_id uuid NOT NULL UNIQUE,
        offering_id uuid NOT NULL,
        title text NOT NULL,
        status text NOT NULL DEFAULT 'draft'
            CHECK (status IN ('draft','needs_evidence','accepted','dismissed')),
        current_revision int NOT NULL DEFAULT 1,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, id),
        FOREIGN KEY (org_id, run_id) REFERENCES investigation_run(org_id, id),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id)
    );
    CREATE TABLE finding_revision (
        finding_id uuid NOT NULL REFERENCES finding(id),
        revision int NOT NULL,
        org_id uuid NOT NULL,
        source text NOT NULL CHECK (source IN ('agent','reviewer')),
        content jsonb NOT NULL,
        decision text,
        reason text,
        created_by uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (finding_id, revision)
    );
    CREATE FUNCTION finding_revision_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'finding_revision is append-only'; END $$;
    CREATE TRIGGER finding_revision_append_only BEFORE UPDATE OR DELETE ON finding_revision
        FOR EACH ROW EXECUTE FUNCTION finding_revision_immutable();
    """)


def downgrade():
    op.execute("""DROP TABLE IF EXISTS finding_revision, finding, evidence_ref, tool_audit, investigation_run, agent_profile CASCADE;
                  DROP FUNCTION IF EXISTS finding_revision_immutable()""")
