"""P10 Governed Automation (one governed publication flow; disabled unless P15_PUBLICATION_ENABLED=1).

Entities follow the P10 feeder: publication_intent, publication_approval, dispatch_attempt and
reconciliation_receipt. Every child carries org_id with a composite foreign key to its parent, so a
row can never belong to another organization or another intent (the lesson of P15-GAP-0016).
synthetic_publication_sink is the store of the SYNTHETIC target system used for qualification; no live
source adapter exists.

Bounded verification (P10-FIND-001..005): the intent binds the exact target record and observation that was
reviewed; attempts reference their generic job through (org_id, job_id); human attestations are stored
separately from machine-verified read-back. `job` gains UNIQUE (org_id, id) (additive) for that reference.
"""
from alembic import op

revision = "0011_p10"
down_revision = "0010_p09"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    ALTER TABLE job ADD CONSTRAINT job_org_id_id_key UNIQUE (org_id, id);
    CREATE TABLE publication_intent (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, intervention_id uuid NOT NULL, connection_id uuid NOT NULL,
        target_id text NOT NULL, action text NOT NULL CHECK (action IN ('add_work_note')),
        payload jsonb NOT NULL, canonical_payload_hash text NOT NULL CHECK (canonical_payload_hash ~ '^[0-9a-f]{64}$'),
        credential_ref text NOT NULL, connection_version int NOT NULL,
        target_record_id uuid NOT NULL, target_observation_id uuid NOT NULL, target_provider_version timestamptz NOT NULL,
        status text NOT NULL DEFAULT 'awaiting_approval'
            CHECK (status IN ('awaiting_approval','approved','dispatching','unknown','succeeded','attested','failed','revoked')),
        version int NOT NULL DEFAULT 1, requested_by uuid NOT NULL REFERENCES principal(id),
        created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (org_id, id),
        FOREIGN KEY (org_id, intervention_id) REFERENCES intervention(org_id, id),
        FOREIGN KEY (org_id, connection_id) REFERENCES integration_connection(org_id, id),
        FOREIGN KEY (org_id, target_record_id) REFERENCES source_record(org_id, id)
    );
    CREATE TABLE publication_approval (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, intent_id uuid NOT NULL, intent_version int NOT NULL,
        payload_hash text NOT NULL, target_id text NOT NULL, credential_ref text NOT NULL, connection_version int NOT NULL,
        target_observation_id uuid NOT NULL, policy_version text NOT NULL, approved_by uuid NOT NULL REFERENCES principal(id), approved_at timestamptz NOT NULL DEFAULT now(),
        expires_at timestamptz NOT NULL, revoked_at timestamptz, revoked_by uuid REFERENCES principal(id), revoke_reason text,
        UNIQUE (org_id, id), UNIQUE (intent_id, id),
        FOREIGN KEY (org_id, intent_id) REFERENCES publication_intent(org_id, id),
        CHECK (expires_at > approved_at)
    );
    CREATE UNIQUE INDEX publication_one_live_approval ON publication_approval (intent_id) WHERE revoked_at IS NULL;
    CREATE TABLE dispatch_attempt (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, intent_id uuid NOT NULL, approval_id uuid NOT NULL,
        job_id uuid, fence int, stable_effect_key text NOT NULL,
        state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','sending','unknown','succeeded','attested','failed','blocked')),
        error_code text, detail text, source_ref text, requested_by uuid NOT NULL REFERENCES principal(id), idempotency_key text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(), sent_at timestamptz, finished_at timestamptz,
        UNIQUE (org_id, id), UNIQUE (intent_id, id), UNIQUE (org_id, idempotency_key),
        FOREIGN KEY (org_id, intent_id) REFERENCES publication_intent(org_id, id),
        FOREIGN KEY (intent_id, approval_id) REFERENCES publication_approval(intent_id, id),
        FOREIGN KEY (org_id, job_id) REFERENCES job(org_id, id)
    );
    -- at most one attempt in flight or awaiting reconciliation, and at most one effective attempt, per intent
    CREATE UNIQUE INDEX dispatch_one_open ON dispatch_attempt (intent_id) WHERE state IN ('queued','sending','unknown');
    CREATE UNIQUE INDEX dispatch_one_effect ON dispatch_attempt (intent_id) WHERE state IN ('succeeded','attested');
    CREATE TABLE reconciliation_receipt (
        id uuid PRIMARY KEY, org_id uuid NOT NULL, intent_id uuid NOT NULL, attempt_id uuid NOT NULL,
        method text NOT NULL CHECK (method IN ('acknowledgement','read_back','manual')),
        outcome text NOT NULL CHECK (outcome IN ('verified','absent','mismatch','attested_present','attested_absent')),
        target_id text NOT NULL, effect_key text NOT NULL,
        source_id text, observed_digest text, expected_digest text NOT NULL, evidence_inspected text, note text,
        verified_by uuid REFERENCES principal(id), verified_at timestamptz NOT NULL DEFAULT now(),
        -- a human attestation is never machine evidence, and always names who checked what
        CHECK ((method = 'manual') = (outcome IN ('attested_present','attested_absent'))),
        CHECK (method <> 'manual' OR (verified_by IS NOT NULL AND evidence_inspected IS NOT NULL AND note IS NOT NULL AND observed_digest IS NULL)),
        FOREIGN KEY (org_id, intent_id) REFERENCES publication_intent(org_id, id),
        FOREIGN KEY (intent_id, attempt_id) REFERENCES dispatch_attempt(intent_id, id)
    );
    CREATE TABLE synthetic_publication_sink (
        effect_key text PRIMARY KEY, source_id text NOT NULL UNIQUE, target_id text NOT NULL, action text NOT NULL,
        body jsonb NOT NULL, digest text NOT NULL, written_at timestamptz NOT NULL DEFAULT now()
    );
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS synthetic_publication_sink, reconciliation_receipt, dispatch_attempt, publication_approval, publication_intent CASCADE")
    op.execute("ALTER TABLE job DROP CONSTRAINT IF EXISTS job_org_id_id_key")
