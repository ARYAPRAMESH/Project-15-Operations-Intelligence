"""P01 organization, identity and service management.

Every business table carries org_id; org-owned references use composite foreign
keys (org_id, id) so a corrupt or malicious write cannot join across
organizations. Effective-dated ownership and resolver relationships use
tstzrange with GiST exclusion constraints so periods can never overlap.
Audit events are append-only (UPDATE/DELETE rejected by trigger).
"""
from alembic import op

revision = "0002_p01"
down_revision = "0001_p00"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
    CREATE TABLE organization (
        id uuid PRIMARY KEY,
        key text NOT NULL UNIQUE,
        name text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE principal (
        id uuid PRIMARY KEY,
        issuer text NOT NULL,
        subject text NOT NULL,
        display_name text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (issuer, subject)
    );
    CREATE TABLE membership (
        org_id uuid NOT NULL REFERENCES organization(id),
        principal_id uuid NOT NULL REFERENCES principal(id),
        status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended')),
        title text,
        version int NOT NULL DEFAULT 1,
        created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (org_id, principal_id)
    );
    CREATE TABLE team (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL REFERENCES organization(id),
        key text NOT NULL,
        name text NOT NULL,
        kind text NOT NULL CHECK (kind IN ('support','resolver')),
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, key), UNIQUE (org_id, id)
    );
    CREATE TABLE team_member (
        org_id uuid NOT NULL,
        team_id uuid NOT NULL,
        principal_id uuid NOT NULL,
        PRIMARY KEY (org_id, team_id, principal_id),
        FOREIGN KEY (org_id, team_id) REFERENCES team(org_id, id),
        FOREIGN KEY (org_id, principal_id) REFERENCES membership(org_id, principal_id)
    );
    CREATE TABLE offering (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL REFERENCES organization(id),
        key text NOT NULL,
        name text NOT NULL,
        ownership_version int NOT NULL DEFAULT 1,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, key), UNIQUE (org_id, id)
    );
    CREATE TABLE offering_version (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        offering_id uuid NOT NULL,
        owner_team_id uuid NOT NULL,
        criticality text NOT NULL CHECK (criticality IN ('critical','high','medium','low')),
        calendar_key text NOT NULL DEFAULT 'standard',
        valid tstzrange NOT NULL CHECK (NOT isempty(valid) AND lower(valid) IS NOT NULL),
        created_by uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id),
        FOREIGN KEY (org_id, owner_team_id) REFERENCES team(org_id, id),
        EXCLUDE USING gist (org_id WITH =, offering_id WITH =, valid WITH &&)
    );
    CREATE TABLE resolver_relation (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        offering_id uuid NOT NULL,
        resolver_team_id uuid NOT NULL,
        valid tstzrange NOT NULL CHECK (NOT isempty(valid) AND lower(valid) IS NOT NULL),
        version int NOT NULL DEFAULT 1,
        created_by uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (org_id, offering_id) REFERENCES offering(org_id, id),
        FOREIGN KEY (org_id, resolver_team_id) REFERENCES team(org_id, id),
        EXCLUDE USING gist (org_id WITH =, offering_id WITH =, resolver_team_id WITH =, valid WITH &&)
    );
    CREATE TABLE role_grant (
        id uuid PRIMARY KEY,
        org_id uuid NOT NULL,
        principal_id uuid NOT NULL,
        role text NOT NULL CHECK (role IN ('org_admin','data_steward','operations_manager',
                                           'offering_lead','leadership','auditor')),
        scope_type text NOT NULL CHECK (scope_type IN ('org','offering')),
        scope_id uuid,
        valid_from timestamptz NOT NULL DEFAULT now(),
        valid_to timestamptz,
        version int NOT NULL DEFAULT 1,
        created_by uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (org_id, principal_id) REFERENCES membership(org_id, principal_id),
        FOREIGN KEY (org_id, scope_id) REFERENCES offering(org_id, id),
        CHECK ((scope_type = 'org') = (scope_id IS NULL)),
        CHECK (valid_to IS NULL OR valid_to > valid_from)
    );
    CREATE TABLE app_session (
        token_hash text PRIMARY KEY,
        principal_id uuid NOT NULL REFERENCES principal(id),
        org_id uuid NOT NULL REFERENCES organization(id),
        created_at timestamptz NOT NULL DEFAULT now(),
        expires_at timestamptz NOT NULL,
        revoked_at timestamptz
    );
    CREATE TABLE audit_event (
        id bigserial PRIMARY KEY,
        org_id uuid REFERENCES organization(id),
        actor_id uuid,
        actor_kind text NOT NULL DEFAULT 'principal',
        action text NOT NULL,
        target_type text NOT NULL,
        target_id text,
        result text NOT NULL,
        correlation_id text,
        policy_version text NOT NULL DEFAULT 'p01-rbac-1',
        before_ref jsonb,
        after_ref jsonb,
        at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX audit_event_org_at ON audit_event (org_id, id DESC);
    CREATE FUNCTION audit_event_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'audit_event is append-only'; END $$;
    CREATE TRIGGER audit_event_no_mutation BEFORE UPDATE OR DELETE ON audit_event
        FOR EACH ROW EXECUTE FUNCTION audit_event_append_only();
    """)


def downgrade():
    op.execute("""
    DROP TABLE IF EXISTS audit_event, app_session, role_grant, resolver_relation, offering_version,
        offering, team_member, team, membership, principal, organization CASCADE;
    DROP FUNCTION IF EXISTS audit_event_append_only();
    """)
