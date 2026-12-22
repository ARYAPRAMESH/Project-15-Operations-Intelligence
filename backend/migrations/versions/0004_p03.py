"""P03 Portfolio Intelligence Centre.

Versioned SYNTHETIC measurement policy (SLA targets, pause rules, calendar, signal
rules), stored metric snapshots, rule-based signals and immutable review briefs.
"""
from alembic import op

revision = "0004_p03"
down_revision = "0003_p02"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE measurement_policy (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL REFERENCES organization(id),
        version int NOT NULL,
        label text NOT NULL,
        provenance text NOT NULL DEFAULT 'synthetic' CHECK (provenance IN ('synthetic','approved_production')),
        timezone text NOT NULL DEFAULT 'UTC',
        clock text NOT NULL DEFAULT 'elapsed_24x7' CHECK (clock IN ('elapsed_24x7')),
        targets jsonb NOT NULL,
        pause_statuses text[] NOT NULL DEFAULT '{}',
        rules jsonb NOT NULL,
        status text NOT NULL DEFAULT 'current' CHECK (status IN ('current','superseded')),
        created_by uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        note text,
        UNIQUE (org_id, version), UNIQUE (org_id, id)
    );
    CREATE UNIQUE INDEX measurement_policy_one_current ON measurement_policy (org_id) WHERE status = 'current';

    CREATE TABLE metric_snapshot (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        offering_id uuid NOT NULL,
        cutoff timestamptz NOT NULL,
        window_days int NOT NULL,
        policy_id uuid NOT NULL,
        definition_version text NOT NULL,
        metrics jsonb NOT NULL,
        coverage jsonb NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, offering_id, cutoff, window_days, policy_id, definition_version),
        UNIQUE (org_id, id),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id),
        FOREIGN KEY (org_id, policy_id) REFERENCES measurement_policy(org_id, id)
    );
    CREATE TABLE signal (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        snapshot_id uuid NOT NULL,
        offering_id uuid NOT NULL,
        kind text NOT NULL,
        status text NOT NULL CHECK (status IN ('raised','suppressed_low_sample','unavailable')),
        severity text NOT NULL CHECK (severity IN ('high','medium','low')),
        ordinal int NOT NULL,
        rule_version text NOT NULL,
        detail jsonb NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (snapshot_id, kind),
        FOREIGN KEY (org_id, snapshot_id) REFERENCES metric_snapshot(org_id, id),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id)
    );
    CREATE TABLE review_brief (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL REFERENCES organization(id),
        title text NOT NULL,
        cutoff timestamptz NOT NULL,
        window_days int NOT NULL,
        policy_id uuid NOT NULL,
        metric_set_version text NOT NULL,
        scope jsonb NOT NULL,
        content jsonb NOT NULL,
        created_by uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, id),
        FOREIGN KEY (org_id, policy_id) REFERENCES measurement_policy(org_id, id)
    );
    CREATE FUNCTION review_brief_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'review_brief is immutable'; END $$;
    CREATE TRIGGER review_brief_no_update BEFORE UPDATE OR DELETE ON review_brief
        FOR EACH ROW EXECUTE FUNCTION review_brief_immutable();
    """)


def downgrade():
    op.execute("""DROP TABLE IF EXISTS review_brief, signal, metric_snapshot, measurement_policy CASCADE;
                  DROP FUNCTION IF EXISTS review_brief_immutable()""")
