"""Human dispatch permissions and durable uncertain-ownership reconciliation.

Additive only: existing runs have no approval policy unless explicitly rebound.
Existing acknowledged terminal leases gain cases referencing original audit events;
no historical row or event is rewritten and no execution evidence is invented.
Backfill timestamps record actual insertion; the linked immutable event retains
the original ownership-termination time.
"""

from alembic import op

revision = "a034a3b720fc"
down_revision = "5a28ca29f8df"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "ALTER TABLE task_leases ADD CONSTRAINT uq_lease_identity_fence UNIQUE (id,task_id,run_id,project_id,worker_id,fence_epoch)"
    )
    op.execute(
        "ALTER TABLE orchestration_events ADD CONSTRAINT uq_orch_event_task_scope UNIQUE (id,run_id,project_id,task_id)"
    )
    op.execute("""
CREATE TABLE approval_policies (
	id UUID NOT NULL,
	workspace_id UUID NOT NULL,
	project_id UUID NOT NULL,
	run_id UUID,
	version INTEGER NOT NULL,
	rules JSONB NOT NULL,
	reviewer_role VARCHAR(20) NOT NULL,
	approval_ttl_seconds INTEGER NOT NULL,
	created_by UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_approval_policy_scope UNIQUE (id, version, project_id, workspace_id),
	CONSTRAINT fk_approval_policy_project FOREIGN KEY(project_id, workspace_id) REFERENCES projects (id, workspace_id),
	CONSTRAINT fk_approval_policy_run FOREIGN KEY(run_id, project_id) REFERENCES orchestration_runs (id, project_id),
	CONSTRAINT approval_policy_bounds CHECK (version > 0 AND approval_ttl_seconds BETWEEN 2 AND 86400),
	CONSTRAINT approval_policy_reviewer CHECK (reviewer_role IN ('owner','owner_admin')),
	CONSTRAINT approval_policy_rules CHECK (jsonb_typeof(rules)='object' AND rules ?& ARRAY['require_all','categories','priorities','task_ids'] AND (rules - ARRAY['require_all','categories','priorities','task_ids'])='{}'::jsonb AND jsonb_typeof(rules->'require_all')='boolean' AND jsonb_typeof(rules->'categories')='array' AND jsonb_typeof(rules->'priorities')='array' AND jsonb_typeof(rules->'task_ids')='array'),
	CONSTRAINT approval_policy_task_scope CHECK (run_id IS NOT NULL OR rules->'task_ids'='[]'::jsonb),
	FOREIGN KEY(created_by) REFERENCES users (id)
)
    """)
    op.execute(
        """CREATE UNIQUE INDEX uq_project_approval_policy_version ON approval_policies (project_id, version) WHERE run_id IS NULL"""
    )
    op.execute(
        """CREATE UNIQUE INDEX uq_run_approval_policy_version ON approval_policies (run_id, version) WHERE run_id IS NOT NULL"""
    )
    op.execute("""
CREATE TABLE human_mutation_receipts (
	id UUID NOT NULL,
	run_id UUID,
	project_id UUID NOT NULL,
	actor_id UUID NOT NULL,
	client_request_id UUID NOT NULL,
	operation VARCHAR(40) NOT NULL,
	request_hash VARCHAR(64) NOT NULL,
	response JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_human_receipt_run FOREIGN KEY(run_id, project_id) REFERENCES orchestration_runs (id, project_id),
	CONSTRAINT fk_human_receipt_project FOREIGN KEY(project_id) REFERENCES projects (id),
	CONSTRAINT uq_human_mutation_request UNIQUE (project_id, actor_id, client_request_id),
	CONSTRAINT human_receipt_scope CHECK ((run_id IS NULL) = (operation='project_policy')),
	CONSTRAINT human_receipt_hash CHECK (request_hash ~ '^[0-9a-f]{64}$'),
	CONSTRAINT human_receipt_response CHECK (jsonb_typeof(response)='object'),
	FOREIGN KEY(actor_id) REFERENCES users (id)
)
    """)
    op.execute("""
CREATE TABLE dispatch_approvals (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	project_id UUID NOT NULL,
	workspace_id UUID NOT NULL,
	task_id UUID NOT NULL,
	policy_id UUID NOT NULL,
	policy_version INTEGER NOT NULL,
	architecture_id UUID NOT NULL,
	architecture_version INTEGER NOT NULL,
	architecture_revision INTEGER NOT NULL,
	snapshot_hash VARCHAR(64) NOT NULL,
	task_hash VARCHAR(64) NOT NULL,
	status VARCHAR(20) NOT NULL,
	revision INTEGER NOT NULL,
	created_by UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_dispatch_approval_project FOREIGN KEY(project_id, workspace_id) REFERENCES projects (id, workspace_id),
	CONSTRAINT fk_dispatch_approval_run FOREIGN KEY(run_id, project_id) REFERENCES orchestration_runs (id, project_id),
	CONSTRAINT fk_dispatch_approval_task FOREIGN KEY(task_id, run_id, project_id) REFERENCES orchestration_tasks (id, run_id, project_id),
	CONSTRAINT fk_dispatch_approval_policy FOREIGN KEY(policy_id, policy_version, project_id, workspace_id) REFERENCES approval_policies (id, version, project_id, workspace_id),
	CONSTRAINT fk_dispatch_approval_arch FOREIGN KEY(architecture_id, project_id) REFERENCES architecture_versions (id, project_id),
	CONSTRAINT uq_dispatch_approval_run UNIQUE (id, run_id, project_id),
	CONSTRAINT uq_dispatch_approval_binding UNIQUE (id, task_id, run_id, project_id, policy_id, policy_version),
	CONSTRAINT dispatch_approval_status CHECK (status IN ('pending','approved','rejected','revoked','expired')),
	CONSTRAINT dispatch_approval_versions CHECK (revision > 0 AND policy_version > 0 AND architecture_version > 0 AND architecture_revision > 0),
	CONSTRAINT dispatch_approval_hashes CHECK (snapshot_hash ~ '^[0-9a-f]{64}$' AND task_hash ~ '^[0-9a-f]{64}$'),
	CONSTRAINT dispatch_approval_expiration CHECK (created_at < expires_at),
	FOREIGN KEY(created_by) REFERENCES users (id)
)
    """)
    op.execute(
        """CREATE INDEX ix_dispatch_approval_expiry ON dispatch_approvals (status, expires_at)"""
    )
    op.execute(
        """CREATE INDEX ix_dispatch_approval_run ON dispatch_approvals (run_id, created_at, id)"""
    )
    op.execute(
        """CREATE UNIQUE INDEX uq_active_dispatch_approval ON dispatch_approvals (task_id, policy_id) WHERE status IN ('pending','approved')"""
    )
    op.execute("""
CREATE TABLE run_policy_assignments (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	project_id UUID NOT NULL,
	workspace_id UUID NOT NULL,
	policy_id UUID NOT NULL,
	policy_version INTEGER NOT NULL,
	assigned_by UUID NOT NULL,
	run_revision INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_run_policy_project FOREIGN KEY(project_id, workspace_id) REFERENCES projects (id, workspace_id),
	CONSTRAINT fk_run_policy_run FOREIGN KEY(run_id, project_id) REFERENCES orchestration_runs (id, project_id),
	CONSTRAINT fk_run_policy_policy FOREIGN KEY(policy_id, policy_version, project_id, workspace_id) REFERENCES approval_policies (id, version, project_id, workspace_id),
	CONSTRAINT uq_run_policy_revision UNIQUE (run_id, run_revision),
	CONSTRAINT run_policy_counters CHECK (policy_version > 0 AND run_revision > 0),
	FOREIGN KEY(assigned_by) REFERENCES users (id)
)
    """)
    op.execute(
        """CREATE INDEX ix_run_policy_current ON run_policy_assignments (run_id, run_revision)"""
    )
    op.execute("""
CREATE TABLE approval_decisions (
	id UUID NOT NULL,
	approval_id UUID NOT NULL,
	run_id UUID NOT NULL,
	project_id UUID NOT NULL,
	decision VARCHAR(20) NOT NULL,
	actor_id UUID,
	actor_role VARCHAR(12) NOT NULL,
	justification VARCHAR(2000) NOT NULL,
	expected_revision INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_approval_decision_run FOREIGN KEY(run_id, project_id) REFERENCES orchestration_runs (id, project_id),
	CONSTRAINT fk_approval_decision_request FOREIGN KEY(approval_id, run_id, project_id) REFERENCES dispatch_approvals (id, run_id, project_id),
	CONSTRAINT approval_decision_type CHECK (decision IN ('approve','reject','revoke','expire')),
	CONSTRAINT approval_decision_revision CHECK (expected_revision > 0),
	CONSTRAINT uq_approval_decision_revision UNIQUE (approval_id, expected_revision),
	CONSTRAINT approval_decision_actor CHECK ((decision='expire' AND actor_role='system' AND actor_id IS NULL) OR (decision!='expire' AND actor_role IN ('owner','admin') AND actor_id IS NOT NULL)),
	CONSTRAINT approval_decision_revoker CHECK (decision!='revoke' OR actor_role='owner'),
	FOREIGN KEY(actor_id) REFERENCES users (id)
)
    """)
    op.execute(
        """CREATE INDEX ix_approval_decision_request ON approval_decisions (approval_id, created_at, id)"""
    )
    op.execute("""
CREATE TABLE lease_approval_records (
	lease_id UUID NOT NULL,
	run_id UUID NOT NULL,
	project_id UUID NOT NULL,
	task_id UUID NOT NULL,
	worker_id UUID NOT NULL,
	fence_epoch INTEGER NOT NULL,
	approval_id UUID NOT NULL,
	policy_id UUID NOT NULL,
	policy_version INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (lease_id),
	CONSTRAINT fk_lease_approval_lease FOREIGN KEY(lease_id, task_id, run_id, project_id, worker_id, fence_epoch) REFERENCES task_leases (id, task_id, run_id, project_id, worker_id, fence_epoch),
	CONSTRAINT fk_lease_approval_request FOREIGN KEY(approval_id, task_id, run_id, project_id, policy_id, policy_version) REFERENCES dispatch_approvals (id, task_id, run_id, project_id, policy_id, policy_version),
	CONSTRAINT lease_approval_counters CHECK (policy_version > 0 AND fence_epoch > 0)
)
    """)
    op.execute("""
CREATE TABLE reconciliation_cases (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	project_id UUID NOT NULL,
	workspace_id UUID NOT NULL,
	task_id UUID NOT NULL,
	dispatch_id UUID NOT NULL,
	lease_id UUID NOT NULL,
	worker_id UUID NOT NULL,
	original_fence_epoch INTEGER NOT NULL,
	cause VARCHAR(64) NOT NULL,
	status VARCHAR(32) NOT NULL,
	revision INTEGER NOT NULL,
	source_event_id UUID NOT NULL,
	effects_unknown BOOLEAN NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_reconciliation_project FOREIGN KEY(project_id, workspace_id) REFERENCES projects (id, workspace_id),
	CONSTRAINT fk_reconciliation_run FOREIGN KEY(run_id, project_id) REFERENCES orchestration_runs (id, project_id),
	CONSTRAINT fk_reconciliation_task FOREIGN KEY(task_id, run_id, project_id) REFERENCES orchestration_tasks (id, run_id, project_id),
	CONSTRAINT fk_reconciliation_dispatch FOREIGN KEY(dispatch_id, task_id, run_id, project_id) REFERENCES task_dispatches (id, task_id, run_id, project_id),
	CONSTRAINT fk_reconciliation_lease FOREIGN KEY(lease_id, task_id, run_id, project_id, worker_id, original_fence_epoch) REFERENCES task_leases (id, task_id, run_id, project_id, worker_id, fence_epoch),
	CONSTRAINT uq_reconciliation_lease UNIQUE (lease_id),
	CONSTRAINT uq_reconciliation_run UNIQUE (id, run_id, project_id),
	CONSTRAINT fk_reconciliation_cause_event FOREIGN KEY(source_event_id, run_id, project_id, task_id) REFERENCES orchestration_events (id, run_id, project_id, task_id),
	CONSTRAINT reconciliation_status CHECK (status IN ('open','redispatch_authorized','cancelled')),
	CONSTRAINT reconciliation_counters CHECK (revision > 0 AND original_fence_epoch > 0),
	CONSTRAINT reconciliation_uncertainty CHECK (effects_unknown = true),
	CONSTRAINT reconciliation_cause CHECK (length(trim(cause)) BETWEEN 1 AND 64)
)
    """)
    op.execute(
        """CREATE INDEX ix_reconciliation_open ON reconciliation_cases (run_id, status, created_at, id)"""
    )
    op.execute("""
CREATE TABLE reconciliation_decisions (
	id UUID NOT NULL,
	case_id UUID NOT NULL,
	run_id UUID NOT NULL,
	project_id UUID NOT NULL,
	decision VARCHAR(32) NOT NULL,
	actor_id UUID NOT NULL,
	actor_role VARCHAR(12) NOT NULL,
	justification VARCHAR(2000) NOT NULL,
	risk_acknowledged BOOLEAN NOT NULL,
	recovery_attempt INTEGER NOT NULL,
	expected_revision INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_recovery_decision_run FOREIGN KEY(run_id, project_id) REFERENCES orchestration_runs (id, project_id),
	CONSTRAINT fk_recovery_decision_case FOREIGN KEY(case_id, run_id, project_id) REFERENCES reconciliation_cases (id, run_id, project_id),
	CONSTRAINT recovery_decision_type CHECK (decision IN ('keep_blocked','cancel_remaining','authorize_redispatch')),
	CONSTRAINT recovery_decision_role CHECK (actor_role IN ('owner','admin')),
	CONSTRAINT uq_recovery_decision_revision UNIQUE (case_id, expected_revision),
	CONSTRAINT recovery_justification CHECK (length(trim(justification)) BETWEEN 1 AND 2000),
	CONSTRAINT recovery_decision_counters CHECK (recovery_attempt BETWEEN 0 AND 2 AND expected_revision > 0),
	CONSTRAINT recovery_risk_acceptance CHECK (decision!='authorize_redispatch' OR (risk_acknowledged AND recovery_attempt BETWEEN 1 AND 2)),
	FOREIGN KEY(actor_id) REFERENCES users (id)
)
    """)
    op.execute(
        """CREATE INDEX ix_recovery_decision_case ON reconciliation_decisions (case_id, created_at, id)"""
    )
    op.drop_constraint("orch_status", "orchestration_runs", type_="check")
    op.create_check_constraint(
        "orch_status",
        "orchestration_runs",
        "status IN ('created','awaiting_executor','pause_requested','paused','cancelled')",
    )
    op.drop_constraint("orch_event_type", "orchestration_events", type_="check")
    op.create_check_constraint(
        "orch_event_type",
        "orchestration_events",
        "event_type IN ('run_created','run_awaiting_executor','run_cancelled','task_cancelled',"
        "'dispatch_queued','dispatch_withdrawn','lease_claimed','handoff_available',"
        "'handoff_acknowledged','lease_renewed','lease_expired','lease_released','lease_revoked',"
        "'worker_lease_rejected','worker_disabled','task_requires_reconciliation',"
        "'dispatch_exhausted','scheduler_recovered','approval_policy_bound',"
        "'approval_requested','approval_granted','approval_rejected','approval_revoked',"
        "'approval_expired','run_pause_requested','run_paused','run_resumed',"
        "'reconciliation_opened','reconciliation_decided','redispatch_authorized','recovery_blocked')",
    )
    # Replace only the forward lifecycle guard. Snapshot/event protections remain intact.
    op.execute("""
    CREATE OR REPLACE FUNCTION orba_orchestration_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE mutable text[];
    BEGIN
      IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Orchestration audit records cannot be deleted' USING ERRCODE='23514';
      END IF;
      IF TG_TABLE_NAME IN ('orchestration_events','orchestration_dependencies') THEN
        RAISE EXCEPTION 'Orchestration audit records are immutable' USING ERRCODE='23514';
      END IF;
      mutable := CASE WHEN TG_TABLE_NAME = 'orchestration_runs'
        THEN ARRAY['status','revision','last_event_sequence','updated_at','cancelled_at']
        ELSE ARRAY['execution_status','updated_at'] END;
      IF (to_jsonb(NEW)-mutable) IS DISTINCT FROM (to_jsonb(OLD)-mutable) THEN
        RAISE EXCEPTION 'Orchestration snapshot is immutable' USING ERRCODE='23514';
      END IF;
      IF TG_TABLE_NAME = 'orchestration_runs' THEN
        IF NEW.status != OLD.status AND NOT (
          ((OLD.status='created' AND NEW.status='awaiting_executor') OR
           (OLD.status='awaiting_executor' AND NEW.status IN ('pause_requested','cancelled')) OR
           (OLD.status='pause_requested' AND NEW.status IN ('paused','cancelled')) OR
           (OLD.status='paused' AND NEW.status IN ('awaiting_executor','cancelled')))
          AND NEW.revision=OLD.revision+1) THEN
          RAISE EXCEPTION 'Unsupported orchestration transition' USING ERRCODE='23514';
        END IF;
        IF NEW.revision < OLD.revision OR NEW.last_event_sequence < OLD.last_event_sequence THEN
          RAISE EXCEPTION 'Orchestration counters are monotonic' USING ERRCODE='23514';
        END IF;
      ELSIF NEW.execution_status IS DISTINCT FROM OLD.execution_status AND NOT (
        OLD.execution_status='awaiting_executor' AND NEW.execution_status='cancelled'
        AND EXISTS (SELECT 1 FROM orchestration_runs WHERE id=NEW.run_id AND status='cancelled')) THEN
        RAISE EXCEPTION 'No execution transition is supported' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    """)
    # Bind legacy uncertainty to an actual persisted terminal-lease event. Missing
    # audit evidence fails the migration instead of inventing replacement history.
    op.execute("""
    DO $$ BEGIN
      IF EXISTS (
        SELECT 1 FROM task_leases l
        WHERE l.acknowledged_at IS NOT NULL AND l.ended_at IS NOT NULL
          AND NOT EXISTS (
            SELECT 1 FROM orchestration_events e
            WHERE e.run_id=l.run_id AND e.project_id=l.project_id AND e.task_id=l.task_id
              AND e.event_type IN ('lease_expired','lease_released','lease_revoked')
              AND e.details->>'lease_id'=l.id::text
          )
      ) THEN
        RAISE EXCEPTION 'Acknowledged terminal lease lacks original audit evidence';
      END IF;
    END $$;
    INSERT INTO reconciliation_cases
      (id,run_id,project_id,workspace_id,task_id,dispatch_id,lease_id,worker_id,
       original_fence_epoch,cause,status,revision,source_event_id,effects_unknown,created_at,updated_at)
    SELECT md5('orba-stage05c-case-v1:'||l.id::text)::uuid,l.run_id,l.project_id,l.workspace_id,
       l.task_id,l.dispatch_id,l.id,l.worker_id,l.fence_epoch,
       coalesce(l.reason,'legacy_acknowledged_termination'),'open',1,e.id,true,clock_timestamp(),clock_timestamp()
    FROM task_leases l
    CROSS JOIN LATERAL (
      SELECT e.id,e.occurred_at FROM orchestration_events e
      WHERE e.run_id=l.run_id AND e.project_id=l.project_id AND e.task_id=l.task_id
        AND e.event_type IN ('lease_expired','lease_released','lease_revoked')
        AND e.details->>'lease_id'=l.id::text
      ORDER BY e.sequence DESC LIMIT 1
    ) e
    WHERE l.acknowledged_at IS NOT NULL AND l.ended_at IS NOT NULL;
    """)
    op.execute("""
    CREATE FUNCTION orba_human_audit_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE mutable text[];
    BEGIN
      IF TG_OP='DELETE' OR TG_TABLE_NAME NOT IN ('dispatch_approvals','reconciliation_cases') THEN
        RAISE EXCEPTION 'Human control audit records are immutable' USING ERRCODE='23514';
      END IF;
      mutable := CASE TG_TABLE_NAME
        WHEN 'dispatch_approvals' THEN ARRAY['status','revision']
        WHEN 'reconciliation_cases' THEN ARRAY['status','revision','updated_at'] END;
      IF (to_jsonb(NEW)-mutable) IS DISTINCT FROM (to_jsonb(OLD)-mutable) THEN
        RAISE EXCEPTION 'Human control source binding is immutable' USING ERRCODE='23514';
      END IF;
      IF to_jsonb(NEW) IS NOT DISTINCT FROM to_jsonb(OLD) THEN RETURN NEW; END IF;
      IF NEW.revision != OLD.revision+1 THEN
        RAISE EXCEPTION 'Human control revision must advance exactly once' USING ERRCODE='23514';
      END IF;
      IF TG_TABLE_NAME='dispatch_approvals' AND NOT (
        (OLD.status='pending' AND NEW.status IN ('approved','rejected','revoked','expired')) OR
        (OLD.status='approved' AND NEW.status IN ('revoked','expired'))
      ) THEN
        RAISE EXCEPTION 'Unsupported approval transition' USING ERRCODE='23514';
      END IF;
      IF TG_TABLE_NAME='reconciliation_cases' AND NOT (
        OLD.status='open' AND NEW.status IN ('open','redispatch_authorized','cancelled')
      ) THEN
        RAISE EXCEPTION 'Terminal reconciliation cannot be reopened' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE FUNCTION orba_human_binding_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE r orchestration_runs%ROWTYPE;
            p approval_policies%ROWTYPE;
            l task_leases%ROWTYPE;
    BEGIN
      IF TG_TABLE_NAME IN ('run_policy_assignments','dispatch_approvals') THEN
        SELECT * INTO STRICT r FROM orchestration_runs WHERE id=NEW.run_id;
        SELECT * INTO STRICT p FROM approval_policies WHERE id=NEW.policy_id;
        IF r.project_id != NEW.project_id OR r.workspace_id != NEW.workspace_id OR
           p.project_id != NEW.project_id OR p.workspace_id != NEW.workspace_id OR
           p.version != NEW.policy_version OR (p.run_id IS NOT NULL AND p.run_id != NEW.run_id) THEN
          RAISE EXCEPTION 'Approval policy belongs to a different source' USING ERRCODE='23514';
        END IF;
        IF TG_TABLE_NAME='run_policy_assignments' THEN
          IF NEW.run_revision != r.revision THEN
            RAISE EXCEPTION 'Policy assignment must bind the current run revision' USING ERRCODE='23514';
          END IF;
        ELSIF NEW.architecture_id != r.architecture_id OR
              NEW.architecture_version != r.architecture_version OR
              NEW.architecture_revision != r.architecture_revision OR
              NEW.snapshot_hash != r.snapshot_hash THEN
          RAISE EXCEPTION 'Approval source differs from immutable run' USING ERRCODE='23514';
        END IF;
      ELSIF TG_TABLE_NAME='reconciliation_cases' THEN
        SELECT * INTO STRICT l FROM task_leases WHERE id=NEW.lease_id;
        IF l.acknowledged_at IS NULL OR l.ended_at IS NULL THEN
          RAISE EXCEPTION 'Reconciliation requires actual terminated acknowledged ownership' USING ERRCODE='23514';
        END IF;
      END IF;
      RETURN NEW;
    END $$;
    """)
    for table in (
        "approval_policies",
        "run_policy_assignments",
        "dispatch_approvals",
        "approval_decisions",
        "reconciliation_cases",
        "reconciliation_decisions",
        "human_mutation_receipts",
        "lease_approval_records",
    ):
        op.execute(
            f"CREATE TRIGGER {table}_audit_guard BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION orba_human_audit_guard()"
        )
    for table in ("run_policy_assignments", "dispatch_approvals", "reconciliation_cases"):
        op.execute(
            f"CREATE TRIGGER {table}_binding_guard BEFORE INSERT ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION orba_human_binding_guard()"
        )


def downgrade():
    raise RuntimeError(
        "Downgrade would destroy human permission and recovery history; use a reviewed forward migration."
    )
