"""P05 Management Decision Centre.

Decisions bind to an exact finding revision; approval creates exactly one scoped
intervention; intervention state changes are versioned, reasoned and append-only
audited; completed and cancelled are terminal (no reopen policy is approved).
"""
from alembic import op

revision = "0006_p05"
down_revision = "0005_p04"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    ALTER TABLE finding
        ADD COLUMN decision_state text NOT NULL DEFAULT 'awaiting'
            CHECK (decision_state IN ('awaiting','delegated','deferred','approved','rejected','revise_requested')),
        ADD COLUMN decision_version int NOT NULL DEFAULT 0,
        ADD COLUMN delegated_to uuid REFERENCES principal(id),
        ADD COLUMN deferred_until timestamptz;

    CREATE TABLE decision (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        finding_id uuid NOT NULL,
        finding_revision int NOT NULL,
        kind text NOT NULL CHECK (kind IN ('approve','revise','reject','delegate','defer')),
        actor_id uuid NOT NULL REFERENCES principal(id),
        reason text NOT NULL,
        delegate_to uuid REFERENCES principal(id),
        defer_until timestamptz,
        idempotency_key text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, idempotency_key), UNIQUE (org_id, id),
        FOREIGN KEY (org_id, finding_id) REFERENCES finding(org_id, id),
        FOREIGN KEY (finding_id, finding_revision) REFERENCES finding_revision(finding_id, revision)
    );
    CREATE INDEX decision_finding ON decision (finding_id, created_at);

    CREATE TABLE intervention (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        decision_id uuid NOT NULL UNIQUE,
        finding_id uuid NOT NULL,
        offering_id uuid NOT NULL,
        title text NOT NULL,
        description text,
        owner_team_id uuid NOT NULL,
        owner_principal_id uuid REFERENCES principal(id),
        due_at timestamptz NOT NULL,
        review_at timestamptz NOT NULL,
        status text NOT NULL DEFAULT 'planned'
            CHECK (status IN ('planned','in_progress','blocked','escalated','completed','cancelled')),
        blocker text,
        version int NOT NULL DEFAULT 1,
        measure_plan_id uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, id),
        CHECK (review_at >= due_at),
        FOREIGN KEY (org_id, decision_id) REFERENCES decision(org_id, id),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id),
        FOREIGN KEY (org_id, owner_team_id) REFERENCES team(org_id, id)
    );
    CREATE TABLE intervention_transition (
        id bigserial PRIMARY KEY,
        org_id uuid NOT NULL,
        intervention_id uuid NOT NULL,
        version int NOT NULL,
        from_status text,
        to_status text NOT NULL,
        kind text NOT NULL DEFAULT 'status' CHECK (kind IN ('status','assignment','created')),
        reason text NOT NULL,
        detail jsonb,
        actor_id uuid NOT NULL REFERENCES principal(id),
        at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (intervention_id, version),
        FOREIGN KEY (org_id, intervention_id) REFERENCES intervention(org_id, id)
    );
    CREATE FUNCTION intervention_terminal_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF OLD.status IN ('completed','cancelled') THEN
            RAISE EXCEPTION 'intervention % is terminal (%)', OLD.id, OLD.status;
        END IF;
        RETURN NEW;
    END $$;
    CREATE TRIGGER intervention_terminal BEFORE UPDATE ON intervention
        FOR EACH ROW EXECUTE FUNCTION intervention_terminal_guard();
    CREATE FUNCTION intervention_transition_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'intervention_transition is append-only'; END $$;
    CREATE TRIGGER intervention_transition_append_only BEFORE UPDATE OR DELETE ON intervention_transition
        FOR EACH ROW EXECUTE FUNCTION intervention_transition_immutable();
    """)


def downgrade():
    op.execute("""DROP TABLE IF EXISTS intervention_transition, intervention, decision CASCADE;
                  DROP FUNCTION IF EXISTS intervention_terminal_guard(), intervention_transition_immutable();
                  ALTER TABLE finding DROP COLUMN IF EXISTS decision_state, DROP COLUMN IF EXISTS decision_version,
                      DROP COLUMN IF EXISTS delegated_to, DROP COLUMN IF EXISTS deferred_until""")
