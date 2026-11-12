"""Explicit local DBA bootstrap/grants/verification. Never prints connection secrets.

Roles are deliberately separate from schema ownership. Invoke roles only on a new
deployment; it refuses to rotate an existing role implicitly. Reapply grants after
each migration. This is privileged operator tooling, not a public API.
"""

import argparse
import json
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

ROLES = ("orba_migrator", "orba_app", "orba_scheduler", "orba_worker", "orba_backup")
OPERATIONAL = (
    "scheduler_state",
    "task_dispatches",
    "task_leases",
    "handoff_records",
    "worker_identities",
    "worker_credentials",
    "worker_claim_requests",
    "lease_heartbeats",
    "orchestration_runs",
    "orchestration_tasks",
    "orchestration_events",
    "reconciliation_cases",
    "reconciliation_decisions",
    "dispatch_approvals",
    "approval_decisions",
    "lease_approval_records",
    "delivery_attempts",
    "delivery_events",
    "delivery_artifacts",
)


def connect_file(path):
    url = make_url(Path(path).read_text(encoding="utf8").strip())
    return psycopg.connect(
        host=url.host,
        port=url.port or 5432,
        dbname=url.database,
        user=url.username,
        password=url.password,
        connect_timeout=5,
        **dict(url.query),
    )


def configure(db, action, secret_dir=None):
    database = db.info.dbname
    if action == "roles":
        for role in ROLES:
            if db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
                raise ValueError("role_already_exists_no_implicit_rotation")
        for role in ROLES:
            password = (Path(secret_dir) / (role + "-password")).read_text(encoding="utf8").strip()
            if len(password) < 24 or any(c in password for c in "\r\n\0"):
                raise ValueError("invalid_role_credential")
            db.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS"
                ).format(sql.Identifier(role), sql.Literal(password))
            )
        db.execute(
            sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database))
        )
        db.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        db.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                sql.Identifier(database), sql.SQL(",").join(map(sql.Identifier, ROLES))
            )
        )
        db.execute(
            "GRANT USAGE ON SCHEMA public TO orba_app,orba_scheduler,orba_worker,orba_backup"
        )
        db.execute("GRANT USAGE,CREATE ON SCHEMA public TO orba_migrator")
        return {"roles_created": len(ROLES), "credential_values_reported": False}
    if action == "grants":
        db.execute(
            "GRANT SELECT ON ALL TABLES IN SCHEMA public TO orba_app,orba_scheduler,orba_worker,orba_backup"
        )
        db.execute("GRANT INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO orba_app")
        tables = {
            r[0] for r in db.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")
        }
        for table in OPERATIONAL:
            if table in tables:
                db.execute(
                    sql.SQL("GRANT INSERT,UPDATE ON {} TO orba_scheduler,orba_worker").format(
                        sql.Identifier(table)
                    )
                )
        # PostgreSQL SELECT FOR UPDATE needs UPDATE privilege on at least one
        # column. Controllers lock these authority rows but cannot edit their
        # passwords, roles, session state, titles or approved documents.
        for table in (
            "workspaces",
            "projects",
            "users",
            "workspace_members",
            "sessions",
            "approval_policies",
            "product_plans",
            "architecture_versions",
        ):
            db.execute(
                sql.SQL("GRANT UPDATE(id) ON {} TO orba_scheduler,orba_worker").format(
                    sql.Identifier(table)
                )
            )
        db.execute(
            "GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO orba_app,orba_scheduler,orba_worker"
        )
        db.execute("GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO orba_backup")
        return {
            "runtime_roles": 3,
            "schema_owner_is_runtime_role": False,
            "trigger_guards_retained": True,
        }
    if action != "verify":
        raise ValueError("unsupported_action")
    results = []
    for role in ROLES:
        row = db.execute(
            "SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=%s",
            (role,),
        ).fetchone()
        if row is None or any(row):
            raise ValueError("unexpected_role_privileges")
        owns = db.execute(
            "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tableowner=%s", (role,)
        ).fetchone()[0]
        create = db.execute(
            "SELECT has_schema_privilege(%s,'public','CREATE')", (role,)
        ).fetchone()[0]
        if role != "orba_migrator" and (owns or create):
            raise ValueError("runtime_schema_ownership_or_create")
        truncate = db.execute(
            "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND has_table_privilege(%s,quote_ident(schemaname)||'.'||quote_ident(tablename),'TRUNCATE')",
            (role,),
        ).fetchone()[0]
        if role != "orba_migrator" and truncate:
            raise ValueError("runtime_truncate_privilege")
        results.append(
            {
                "role": role,
                "superuser": False,
                "can_create_schema_objects": create,
                "owned_tables": owns,
                "truncate_tables": truncate,
            }
        )
    return {"roles": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["roles", "grants", "verify"])
    parser.add_argument("--database-url-file", type=Path, required=True)
    parser.add_argument("--secrets-directory", type=Path)
    args = parser.parse_args()
    try:
        with connect_file(args.database_url_file) as db:
            result = configure(db, args.action, args.secrets_directory)
        print(json.dumps(result))
        return 0
    except Exception:  # noqa: BLE001 - SQL and connection exceptions can contain secrets
        print(json.dumps({"status": "failed", "category": "database_operator_action_failed"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
