"""Operator-only backup/restore through the existing PostgreSQL container.

Docker administration is already privileged. This command never mounts Docker in
the API or a task. Archives contain private data: keep them outside the checkout,
encrypt them for off-host storage, and retain only hash metadata in reports.
Restore refuses nonempty databases and requires a new *_restore_<nonce> name.
It never creates/drops a database, disables triggers, cleans or overwrites data.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from scripts.worker_admin import private_file


def archive(action, docker, container, database, path):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,99}", container) or not re.fullmatch(
        r"[a-z][a-z0-9_]{0,62}", database
    ):
        raise ValueError("invalid_target")
    inspect = subprocess.run(
        [
            docker,
            "inspect",
            "--format",
            '{{index .Config.Labels "com.docker.compose.service"}}',
            container,
        ],
        check=False,
        capture_output=True,
        timeout=5,
    )
    if inspect.returncode or inspect.stdout.strip() != b"postgres":
        raise ValueError("explicit_postgres_container_required")
    base = [docker, "exec", "-i", container]
    if action == "backup":
        private_file(path, "")  # Exclusive creation, owner-only before any private byte.
        with path.open("wb") as output:
            result = subprocess.run(
                [
                    *base,
                    "pg_dump",
                    "-U",
                    "orba_backup",
                    "-d",
                    database,
                    "-Fc",
                    "--no-owner",
                    "--no-acl",
                ],
                check=False,
                stdout=output,
                stderr=subprocess.PIPE,
                timeout=120,
            )
        if result.returncode or path.read_bytes()[:5] != b"PGDMP":
            raise ValueError("backup_not_confirmed_private_partial_retained")
    elif action == "restore":
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,40}_restore_[a-z0-9]{8,16}", database):
            raise ValueError("new_restore_database_name_required")
        check = subprocess.run(
            [
                *base,
                "psql",
                "-U",
                "orba_migrator",
                "-d",
                database,
                "-At",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                "SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema')",
            ],
            check=False,
            capture_output=True,
            timeout=10,
        )
        if check.returncode or check.stdout.strip() != b"0":
            raise ValueError("empty_restore_database_required")
        with path.open("rb") as source:
            result = subprocess.run(
                [
                    *base,
                    "pg_restore",
                    "-U",
                    "orba_migrator",
                    "-d",
                    database,
                    "--no-owner",
                    "--no-acl",
                    "--exit-on-error",
                    "--single-transaction",
                ],
                check=False,
                stdin=source,
                capture_output=True,
                timeout=120,
            )
        if result.returncode:
            raise ValueError("restore_not_confirmed")
    else:
        raise ValueError("unsupported_action")
    return {
        "action": action,
        "database": database,
        "native_exit_code": result.returncode,
        "archive_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "archive_bytes": path.stat().st_size,
        "archive_private_not_publishable": True,
        "existing_database_overwritten": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--container", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                archive(args.action, args.docker, args.container, args.database, args.archive)
            )
        )
        return 0
    except Exception:  # noqa: BLE001 - neither private archive data nor libpq errors are public
        print(json.dumps({"status": "failed", "category": "database_archive_not_confirmed"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
