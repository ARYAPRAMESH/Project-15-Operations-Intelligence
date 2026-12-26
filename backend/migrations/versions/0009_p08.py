"""P08 Leadership and Planning Centre.

Scenarios are explorations: immutable versions with pinned inputs, frozen baseline and
results; they never write staffing or source data. Operating reviews freeze scope, cutoff
and scorecard; approved reviews are immutable. Exports (CSV) are rule-versioned, column
limited, expiring, and re-authorized at download.
"""
from alembic import op

revision = "0009_p08"
down_revision = "0008_p07"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE scenario (
        id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES organization(id), title text NOT NULL,
        status text NOT NULL DEFAULT 'exploration' CHECK (status IN ('exploration')),
        created_by uuid NOT NULL REFERENCES principal(id), created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (org_id, id)
    );
    CREATE TABLE scenario_version (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, scenario_id uuid NOT NULL, version int NOT NULL,
        inputs jsonb NOT NULL, assumption_source text NOT NULL, baseline jsonb NOT NULL, result jsonb NOT NULL,
        evidence jsonb NOT NULL, author_id uuid NOT NULL REFERENCES principal(id), created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (scenario_id, version), UNIQUE (org_id, id), FOREIGN KEY (org_id, scenario_id) REFERENCES scenario(org_id, id)
    );
    CREATE FUNCTION p08_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION '% rows are immutable', TG_TABLE_NAME; END $$;
    CREATE TRIGGER scenario_version_immutable BEFORE UPDATE OR DELETE ON scenario_version FOR EACH ROW EXECUTE FUNCTION p08_immutable();

    CREATE TABLE operating_review (
        id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES organization(id), title text NOT NULL,
        cadence text NOT NULL CHECK (cadence IN ('daily','weekly','monthly')), window_days int NOT NULL,
        cutoff timestamptz NOT NULL, scope text[] NOT NULL, scorecard jsonb NOT NULL, scenario_version_ids uuid[] NOT NULL DEFAULT '{}',
        state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','approved')), version int NOT NULL DEFAULT 1,
        created_by uuid NOT NULL REFERENCES principal(id), created_at timestamptz NOT NULL DEFAULT now(),
        approved_by uuid REFERENCES principal(id), approved_at timestamptz, approval_note text, UNIQUE (org_id, id)
    );
    CREATE FUNCTION review_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF TG_OP = 'DELETE' OR OLD.state = 'approved' THEN RAISE EXCEPTION 'approved operating reviews are immutable'; END IF;
        IF NEW.scorecard IS DISTINCT FROM OLD.scorecard OR NEW.cutoff <> OLD.cutoff OR NEW.scope <> OLD.scope THEN
            RAISE EXCEPTION 'review scope, cutoff and scorecard are frozen at preparation';
        END IF;
        RETURN NEW;
    END $$;
    CREATE TRIGGER operating_review_guard BEFORE UPDATE OR DELETE ON operating_review FOR EACH ROW EXECUTE FUNCTION review_guard();

    CREATE TABLE export_artifact (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, review_id uuid NOT NULL, requested_by uuid NOT NULL REFERENCES principal(id),
        format text NOT NULL CHECK (format IN ('csv')), rules_version text NOT NULL, columns text[] NOT NULL, removed_columns text[] NOT NULL,
        content text NOT NULL, sha256 text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL,
        UNIQUE (org_id, id), FOREIGN KEY (org_id, review_id) REFERENCES operating_review(org_id, id)
    );
    CREATE TRIGGER export_artifact_immutable BEFORE UPDATE OR DELETE ON export_artifact FOR EACH ROW EXECUTE FUNCTION p08_immutable();
    """)


def downgrade():
    op.execute("""DROP TABLE IF EXISTS export_artifact, operating_review, scenario_version, scenario CASCADE;
                  DROP FUNCTION IF EXISTS p08_immutable(), review_guard()""")
