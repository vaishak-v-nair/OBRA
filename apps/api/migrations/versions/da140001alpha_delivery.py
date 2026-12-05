"""Add the bounded delivery alpha; preserve all previous source and lifecycle data."""

from alembic import op

revision = "da140001alpha"
down_revision = "a034a3b720fc"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("worker_type", "worker_identities", type_="check")
    op.create_check_constraint(
        "worker_type", "worker_identities", "worker_type IN ('protocol_only','implementation_cli')"
    )
    op.execute("""
CREATE TABLE delivery_specs (
	id UUID NOT NULL,
	task_id UUID NOT NULL,
	run_id UUID NOT NULL,
	project_id UUID NOT NULL,
	workspace_id UUID NOT NULL,
	actor_id UUID NOT NULL,
	request_id UUID NOT NULL,
	request_hash VARCHAR(64) NOT NULL,
	source_hash VARCHAR(64) NOT NULL,
	spec_hash VARCHAR(64) NOT NULL,
	contract JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_delivery_task UNIQUE (task_id),
	CONSTRAINT uq_delivery_request UNIQUE (project_id, actor_id, request_id),
	CONSTRAINT uq_delivery_scope UNIQUE (id, task_id, run_id, project_id),
	CONSTRAINT fk_delivery_task FOREIGN KEY(task_id, run_id, project_id) REFERENCES orchestration_tasks (id, run_id, project_id),
	CONSTRAINT fk_delivery_workspace FOREIGN KEY(project_id, workspace_id) REFERENCES projects (id, workspace_id),
	CONSTRAINT delivery_hash CHECK (spec_hash ~ '^[0-9a-f]{64}$' AND source_hash ~ '^[0-9a-f]{64}$'),
	FOREIGN KEY(actor_id) REFERENCES users (id)
)
    """)
    op.execute("""
CREATE TABLE delivery_attempts (
	id UUID NOT NULL,
	spec_id UUID NOT NULL,
	task_id UUID NOT NULL,
	run_id UUID NOT NULL,
	project_id UUID NOT NULL,
	lease_id UUID NOT NULL,
	worker_id UUID NOT NULL,
	fence_epoch INTEGER NOT NULL,
	state VARCHAR(32) NOT NULL,
	error_code VARCHAR(64),
	provider JSONB,
	qa JSONB,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_delivery_attempt_once UNIQUE (spec_id),
	CONSTRAINT uq_delivery_attempt_lease UNIQUE (lease_id),
	CONSTRAINT fk_delivery_attempt_spec FOREIGN KEY(spec_id, task_id, run_id, project_id) REFERENCES delivery_specs (id, task_id, run_id, project_id),
	CONSTRAINT fk_delivery_attempt_lease FOREIGN KEY(lease_id, task_id, run_id, project_id, worker_id, fence_epoch) REFERENCES task_leases (id, task_id, run_id, project_id, worker_id, fence_epoch),
	CONSTRAINT delivery_attempt_state CHECK (state IN ('provider_reserved','code_received','qa_running','checks_passed','checks_failed','failed','uncertain'))
)
    """)
    op.execute("""
CREATE TABLE delivery_events (
	id UUID NOT NULL,
	attempt_id UUID NOT NULL,
	sequence INTEGER NOT NULL,
	kind VARCHAR(32) NOT NULL,
	occurred_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_delivery_event_sequence UNIQUE (attempt_id, sequence),
	CONSTRAINT delivery_event_sequence CHECK (sequence > 0),
	CONSTRAINT delivery_event_kind CHECK (kind IN ('provider_reserved','code_received','qa_running','checks_passed','checks_failed','failed','uncertain')),
	FOREIGN KEY(attempt_id) REFERENCES delivery_attempts (id)
)
    """)
    op.execute("""
CREATE TABLE delivery_artifacts (
	id UUID NOT NULL,
	attempt_id UUID NOT NULL,
	sha256 VARCHAR(64) NOT NULL,
	body BYTEA NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_delivery_artifact_attempt UNIQUE (attempt_id),
	CONSTRAINT delivery_artifact_size_hash CHECK (sha256 ~ '^[0-9a-f]{64}$' AND octet_length(body) BETWEEN 1 AND 131072),
	FOREIGN KEY(attempt_id) REFERENCES delivery_attempts (id)
)
    """)
    op.execute(
        """CREATE FUNCTION reject_delivery_history_change() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Delivery history is immutable'; END $$"""
    )
    op.execute(
        "CREATE TRIGGER delivery_specs_immutable BEFORE UPDATE OR DELETE ON delivery_specs FOR EACH ROW EXECUTE FUNCTION reject_delivery_history_change()"
    )
    op.execute(
        "CREATE TRIGGER delivery_events_immutable BEFORE UPDATE OR DELETE ON delivery_events FOR EACH ROW EXECUTE FUNCTION reject_delivery_history_change()"
    )
    op.execute(
        "CREATE TRIGGER delivery_artifacts_immutable BEFORE UPDATE OR DELETE ON delivery_artifacts FOR EACH ROW EXECUTE FUNCTION reject_delivery_history_change()"
    )
    op.execute("""CREATE FUNCTION guard_delivery_attempt_binding() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
 IF (OLD.id,OLD.spec_id,OLD.task_id,OLD.run_id,OLD.project_id,OLD.lease_id,OLD.worker_id,OLD.fence_epoch,OLD.created_at)
 IS DISTINCT FROM (NEW.id,NEW.spec_id,NEW.task_id,NEW.run_id,NEW.project_id,NEW.lease_id,NEW.worker_id,NEW.fence_epoch,NEW.created_at)
 THEN RAISE EXCEPTION 'Delivery binding is immutable'; END IF; RETURN NEW; END $$""")
    op.execute(
        "CREATE TRIGGER delivery_attempt_binding BEFORE UPDATE ON delivery_attempts FOR EACH ROW EXECUTE FUNCTION guard_delivery_attempt_binding()"
    )
    op.execute(
        "CREATE TRIGGER delivery_attempt_delete BEFORE DELETE ON delivery_attempts FOR EACH ROW EXECUTE FUNCTION reject_delivery_history_change()"
    )


def downgrade():
    raise RuntimeError("Delivery history is retained; no destructive downgrade is provided.")
