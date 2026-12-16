"""P06 Continuous Improvement Centre.

Recurrence groups (versioned signature) with member evidence; knowledge gaps;
improvements linked to an intervention with a FROZEN baseline plan (policy version,
criteria, windows, cut-off); outcome assessments as revisions with one effective
(non-superseded) result per plan and separate authorized approval.
"""
from alembic import op

revision = "0007_p06"
down_revision = "0006_p05"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE recurrence_group (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        offering_id uuid NOT NULL,
        signature text NOT NULL,
        signature_version text NOT NULL,
        label text NOT NULL,
        record_type text NOT NULL,
        member_count int NOT NULL,
        first_seen timestamptz NOT NULL,
        last_seen timestamptz NOT NULL,
        window_start timestamptz NOT NULL,
        cutoff timestamptz NOT NULL,
        refreshed_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, offering_id, record_type, signature, signature_version), UNIQUE (org_id, id),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id)
    );
    CREATE TABLE recurrence_member (
        group_id uuid NOT NULL REFERENCES recurrence_group(id) ON DELETE CASCADE,
        record_id uuid NOT NULL REFERENCES source_record(id),
        reason text NOT NULL,
        weight numeric NOT NULL DEFAULT 1,
        PRIMARY KEY (group_id, record_id)
    );
    CREATE TABLE improvement (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        offering_id uuid NOT NULL,
        intervention_id uuid NOT NULL UNIQUE,
        recurrence_id uuid,
        title text NOT NULL,
        hypothesis text,
        created_by uuid NOT NULL REFERENCES principal(id),
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, id),
        FOREIGN KEY (org_id, intervention_id) REFERENCES intervention(org_id, id),
        FOREIGN KEY (org_id, recurrence_id) REFERENCES recurrence_group(org_id, id),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id)
    );
    CREATE TABLE knowledge_gap (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        improvement_id uuid NOT NULL,
        recurrence_id uuid,
        observed_failure text NOT NULL,
        owner_team_id uuid NOT NULL,
        status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','addressed')),
        created_by uuid NOT NULL REFERENCES principal(id),
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (org_id, improvement_id) REFERENCES improvement(org_id, id),
        FOREIGN KEY (org_id, owner_team_id) REFERENCES team(org_id, id)
    );
    CREATE TABLE baseline_plan (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        improvement_id uuid NOT NULL UNIQUE,
        metric text NOT NULL CHECK (metric IN ('reassignment_rate','sla_breach_rate')),
        policy_id uuid NOT NULL REFERENCES measurement_policy(id),
        policy_version int NOT NULL,
        criteria jsonb NOT NULL,
        change_at timestamptz NOT NULL,
        before_start timestamptz NOT NULL,
        after_end timestamptz NOT NULL,
        frozen_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, id),
        FOREIGN KEY (org_id, improvement_id) REFERENCES improvement(org_id, id)
    );
    CREATE FUNCTION baseline_plan_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'baseline_plan is frozen at approval'; END $$;
    CREATE TRIGGER baseline_plan_immutable BEFORE UPDATE OR DELETE ON baseline_plan
        FOR EACH ROW EXECUTE FUNCTION baseline_plan_frozen();

    CREATE TABLE outcome_assessment (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        plan_id uuid NOT NULL,
        revision int NOT NULL,
        result text NOT NULL CHECK (result IN ('improved','no_change','worsened','inconclusive')),
        comparison jsonb NOT NULL,
        limitations jsonb NOT NULL,
        note text,
        state text NOT NULL DEFAULT 'submitted' CHECK (state IN ('submitted','approved','superseded')),
        supersedes int,
        idempotency_key text NOT NULL,
        submitted_by uuid NOT NULL REFERENCES principal(id),
        submitted_at timestamptz NOT NULL DEFAULT now(),
        approved_by uuid REFERENCES principal(id),
        approved_at timestamptz,
        UNIQUE (plan_id, revision), UNIQUE (org_id, idempotency_key),
        FOREIGN KEY (org_id, plan_id) REFERENCES baseline_plan(org_id, id)
    );
    CREATE UNIQUE INDEX outcome_one_effective ON outcome_assessment (plan_id) WHERE state <> 'superseded';
    CREATE FUNCTION outcome_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'outcome_assessment is append-only'; END IF;
        IF NEW.result IS DISTINCT FROM OLD.result OR NEW.comparison IS DISTINCT FROM OLD.comparison
           OR NEW.revision <> OLD.revision OR OLD.state = 'superseded' THEN
            RAISE EXCEPTION 'outcome_assessment content is immutable; submit a correction revision';
        END IF;
        RETURN NEW;
    END $$;
    CREATE TRIGGER outcome_assessment_guard BEFORE UPDATE OR DELETE ON outcome_assessment
        FOR EACH ROW EXECUTE FUNCTION outcome_guard();
    """)


def downgrade():
    op.execute("""DROP TABLE IF EXISTS outcome_assessment, baseline_plan, knowledge_gap, improvement, recurrence_member, recurrence_group CASCADE;
                  DROP FUNCTION IF EXISTS baseline_plan_frozen(), outcome_guard()""")
