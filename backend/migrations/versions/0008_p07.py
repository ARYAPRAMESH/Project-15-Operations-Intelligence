"""P07 Workforce Intelligence.

Workforce evidence (coverage shifts, roster, skills) is loaded from synthetic fixtures with
provenance and is NOT part of the P02 intake contract. Coverage is derived from roster plus
valid skills; missing roster means UNKNOWN. Support requests are versioned with an
append-only transition log. No staff scoring or automated allocation exists.
"""
from alembic import op

revision = "0008_p07"
down_revision = "0007_p06"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE workforce_source (
        id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES organization(id),
        kind text NOT NULL CHECK (kind IN ('coverage','roster','skills')),
        filename text NOT NULL, provenance text NOT NULL CHECK (provenance IN ('supplied_fixture','supplementary_synthetic')),
        row_count int NOT NULL, sha256 text NOT NULL, loaded_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, id), UNIQUE (org_id, filename, sha256)
    );
    CREATE TABLE skill (id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES organization(id), key text NOT NULL, name text NOT NULL,
        UNIQUE (org_id, key), UNIQUE (org_id, id));
    CREATE TABLE staff_member (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, ref text NOT NULL, display_name text NOT NULL, team_id uuid NOT NULL,
        UNIQUE (org_id, ref), UNIQUE (org_id, id), FOREIGN KEY (org_id, team_id) REFERENCES team(org_id, id)
    );
    CREATE TABLE member_skill (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, staff_id uuid NOT NULL, skill_id uuid NOT NULL, offering_id uuid NOT NULL,
        level text NOT NULL, valid tstzrange NOT NULL, source_id uuid NOT NULL,
        FOREIGN KEY (org_id, staff_id) REFERENCES staff_member(org_id, id), FOREIGN KEY (org_id, skill_id) REFERENCES skill(org_id, id),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id), FOREIGN KEY (org_id, source_id) REFERENCES workforce_source(org_id, id)
    );
    CREATE TABLE coverage_shift (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, offering_id uuid NOT NULL, skill_id uuid NOT NULL, shift tstzrange NOT NULL,
        required int NOT NULL CHECK (required >= 0), declared_available int, source_id uuid NOT NULL,
        UNIQUE (org_id, offering_id, skill_id, shift),
        CHECK (NOT isempty(shift) AND NOT lower_inf(shift) AND NOT upper_inf(shift)),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id), FOREIGN KEY (org_id, skill_id) REFERENCES skill(org_id, id),
        FOREIGN KEY (org_id, source_id) REFERENCES workforce_source(org_id, id)
    );
    CREATE TABLE roster_assignment (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, staff_id uuid NOT NULL, offering_id uuid NOT NULL, shift tstzrange NOT NULL, source_id uuid NOT NULL,
        FOREIGN KEY (org_id, staff_id) REFERENCES staff_member(org_id, id), FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id),
        FOREIGN KEY (org_id, source_id) REFERENCES workforce_source(org_id, id)
    );
    CREATE INDEX roster_shift ON roster_assignment USING gist (shift);
    CREATE TABLE support_request (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, offering_id uuid NOT NULL,
        kind text NOT NULL CHECK (kind IN ('backup','mentoring','cross_training','temporary_pairing')),
        skill_id uuid, staff_id uuid, reason text NOT NULL, window_start timestamptz, window_end timestamptz,
        owner_team_id uuid NOT NULL, requested_by uuid NOT NULL REFERENCES principal(id),
        status text NOT NULL DEFAULT 'requested' CHECK (status IN ('requested','approved','declined','completed','cancelled')),
        version int NOT NULL DEFAULT 1, idempotency_key text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, idempotency_key), UNIQUE (org_id, id),
        CHECK (window_end IS NULL OR window_start IS NULL OR window_end > window_start),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id), FOREIGN KEY (org_id, skill_id) REFERENCES skill(org_id, id),
        FOREIGN KEY (org_id, staff_id) REFERENCES staff_member(org_id, id), FOREIGN KEY (org_id, owner_team_id) REFERENCES team(org_id, id)
    );
    CREATE TABLE support_request_transition (
        id bigserial PRIMARY KEY, org_id uuid NOT NULL, request_id uuid NOT NULL, version int NOT NULL,
        from_status text, to_status text NOT NULL, reason text NOT NULL, actor_id uuid NOT NULL REFERENCES principal(id),
        actor_role text NOT NULL, at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (request_id, version), FOREIGN KEY (org_id, request_id) REFERENCES support_request(org_id, id)
    );
    CREATE FUNCTION support_transition_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'support_request_transition is append-only'; END $$;
    CREATE TRIGGER support_transition_append_only BEFORE UPDATE OR DELETE ON support_request_transition
        FOR EACH ROW EXECUTE FUNCTION support_transition_immutable();
    """)


def downgrade():
    op.execute("""DROP TABLE IF EXISTS support_request_transition, support_request, roster_assignment, coverage_shift, member_skill,
                  staff_member, skill, workforce_source CASCADE; DROP FUNCTION IF EXISTS support_transition_immutable()""")
