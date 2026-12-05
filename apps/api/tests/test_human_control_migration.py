"""Real Stage05B-schema upgrade preservation in a rollback-only guarded test schema."""

import hashlib
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from orba.db import make_engine
from orba.human_control_contract import HUMAN_EVENTS
from scripts.test_database import guard_test_url
from tests.conftest import TEST_DATABASE_URL
from tests.scheduler_support import acquire, act, ready


def test_stage05b_ownership_history_survives_human_control_migration_and_case_backfill(client):
    """Current API produces real protocol history; only old-schema SQL is copied."""
    _, run, worker_id, _, headers = ready(client)
    claim = acquire(client, run, headers)
    assert claim.status_code == 201, claim.text
    handoff = claim.json()
    assert act(client, handoff, headers).status_code == 200
    released = act(client, handoff, headers, "release")
    assert released.status_code == 200, released.text
    assert released.json()["lease"]["state"] == "released"
    guard_test_url(TEST_DATABASE_URL)
    schema = "human_control_migration_" + uuid4().hex
    # This list is frozen at Stage05B: no human-control table is copied into the
    # older schema. FK parents precede children, including actual ownership audit.
    tables = [
        "users",
        "workspaces",
        "sessions",
        "workspace_members",
        "workspace_invitations",
        "login_attempts",
        "projects",
        "product_manager_runs",
        "product_plans",
        "product_epics",
        "product_stories",
        "product_acceptance_criteria",
        "architect_runs",
        "architecture_versions",
        "architecture_components",
        "engineering_tasks",
        "task_dependencies",
        "requirement_traces",
        "orchestration_runs",
        "orchestration_tasks",
        "orchestration_dependencies",
        "orchestration_events",
        "scheduler_state",
        "worker_identities",
        "worker_credentials",
        "task_dispatches",
        "task_leases",
        "handoff_records",
        "worker_claim_requests",
        "lease_heartbeats",
    ]
    engine = make_engine(TEST_DATABASE_URL)
    try:
        with engine.connect() as db:
            transaction = db.begin()
            try:
                db.execute(text(f'CREATE SCHEMA "{schema}"'))
                db.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                config = Config("alembic.ini")
                config.attributes["connection"] = db
                command.upgrade(config, "5a28ca29f8df")
                assert db.scalar(text("SELECT current_schema()")) == schema
                db.execute(
                    text("TRUNCATE " + ",".join(f'"{schema}"."{table}"' for table in tables))
                )
                for table in tables:
                    if table == "orchestration_runs":
                        columns = db.scalars(
                            text(
                                "SELECT column_name FROM information_schema.columns "
                                "WHERE table_schema=:schema AND table_name='orchestration_runs' "
                                "ORDER BY ordinal_position"
                            ),
                            {"schema": schema},
                        ).all()
                        projection = ",".join(
                            "'created'" if c == "status" else "1" if c == "revision" else f'"{c}"'
                            for c in columns
                        )
                        db.execute(
                            text(f'INSERT INTO "{table}" SELECT {projection} FROM public."{table}"')
                        )
                    else:
                        db.execute(text(f'INSERT INTO "{table}" SELECT * FROM public."{table}"'))
                # The Stage05A insertion guard requires the historical graph to
                # exist before initial publication. Restore its genuine later
                # revision only after the actual created->awaiting transition.
                db.execute(
                    text("UPDATE orchestration_runs SET status='awaiting_executor',revision=2")
                )
                db.execute(
                    text(
                        "UPDATE orchestration_runs r SET revision=p.revision "
                        "FROM public.orchestration_runs p WHERE p.id=r.id"
                    )
                )
                assert db.scalar(text("SELECT count(*) FROM task_leases")) == 1
                assert db.scalar(text("SELECT count(*) FROM handoff_records")) == 1
                assert db.scalar(text("SELECT count(*) FROM worker_claim_requests")) == 1
                assert (
                    db.scalar(
                        text(
                            "SELECT count(*) FROM orchestration_events WHERE event_type=ANY(:kinds)"
                        ),
                        {"kinds": list(HUMAN_EVENTS)},
                    )
                    == 0
                )

                def hashes(qualifier=""):
                    return {
                        table: hashlib.sha256(
                            db.scalar(
                                text(
                                    f"SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY id),'[]'::jsonb)::text "
                                    f'FROM {qualifier}"{table}" t'
                                )
                            ).encode("utf-8")
                        ).hexdigest()
                        for table in tables
                    }

                before = hashes()
                assert before == hashes("public.")
                command.upgrade(config, "head")
                assert hashes() == before
                cases = db.execute(text("SELECT * FROM reconciliation_cases")).mappings().all()
                assert len(cases) == 1
                case = dict(cases[0])
                lease = db.execute(text("SELECT * FROM task_leases")).mappings().one()
                source_event = (
                    db.execute(
                        text(
                            "SELECT * FROM orchestration_events WHERE event_type='lease_released' "
                            "AND details->>'lease_id'=:lease"
                        ),
                        {"lease": handoff["lease"]["id"]},
                    )
                    .mappings()
                    .one()
                )
                assert case["run_id"] == lease["run_id"] == UUID(run["id"])
                assert case["project_id"] == lease["project_id"] == UUID(run["project_id"])
                assert case["workspace_id"] == lease["workspace_id"] == UUID(run["workspace_id"])
                assert case["task_id"] == lease["task_id"] == source_event["task_id"]
                assert case["dispatch_id"] == lease["dispatch_id"]
                assert case["worker_id"] == lease["worker_id"] == UUID(worker_id)
                assert case["lease_id"] == lease["id"] == UUID(handoff["lease"]["id"])
                assert case["original_fence_epoch"] == lease["fence_epoch"]
                assert case["source_event_id"] == source_event["id"]
                assert case["effects_unknown"] is True and case["status"] == "open"
                assert case["created_at"] >= source_event["occurred_at"]
                assert db.scalar(text("SELECT count(*) FROM approval_policies")) == 0
                assert (
                    db.scalar(
                        text(
                            "SELECT count(*) FROM orchestration_tasks WHERE execution_status!='awaiting_executor'"
                        )
                    )
                    == 0
                )
                command.upgrade(config, "head")
                assert hashes() == before
                assert (
                    dict(db.execute(text("SELECT * FROM reconciliation_cases")).mappings().one())
                    == case
                )
                assert hashes("public.") == before
            finally:
                # No DROP or TRUNCATE touches public; rollback removes the entire
                # isolated schema, its migration version and all copied data.
                transaction.rollback()
    finally:
        engine.dispose()
