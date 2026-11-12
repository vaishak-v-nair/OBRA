"""Focused real PostgreSQL release controls; controlled source is not AI evidence."""

import time
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from orba.delivery_worker import run_once
from orba.models import AuthSession, User
from orba.schemas import RegisterInput
from orba.transactions import phase
from scripts.account_admin import change_account
from tests.conftest import csrf
from tests.test_delivery_alpha import ControlledAgent, sandbox, setup_delivery


def test_closed_registration_rejects_write_without_user_creation(raw_client):
    raw_client.app.state.settings.registration_enabled = False
    csrf(raw_client)
    assert raw_client.get("/api/v1/auth/access-policy").json() == {"registration_enabled": False}
    result = raw_client.post(
        "/api/v1/auth/register",
        json={
            "email": "uninvited@example.com",
            "password": "Synthetic long test password!",
            "display_name": "Uninvited",
        },
    )
    assert result.status_code == 403
    with phase(raw_client.app.state.engine) as db:
        assert db.scalar(select(User.id)) is None


def test_operator_account_recovery_revokes_presented_session(raw_client):
    engine = raw_client.app.state.engine
    profile = RegisterInput(
        email="operator-user@example.com",
        display_name="Alpha user",
        password="Synthetic first password!",
    )
    with phase(engine) as db:
        created = change_account(db, profile)
    csrf(raw_client)
    login = raw_client.post(
        "/api/v1/auth/login", json={"email": profile.email, "password": profile.password}
    )
    assert login.status_code == 200
    profile.password = "Synthetic recovered password!"
    with phase(engine) as db:
        result = change_account(db, profile, user_id=UUID(created["user_id"]))
    assert result["sessions_revoked"] is True
    assert raw_client.get("/api/v1/auth/me").status_code == 401
    with phase(engine) as db:
        assert all(s.revoked_at is not None for s in db.scalars(select(AuthSession)))
    csrf(raw_client)
    assert (
        raw_client.post(
            "/api/v1/auth/login",
            json={"email": profile.email, "password": "Synthetic first password!"},
        ).status_code
        == 401
    )
    csrf(raw_client)
    assert (
        raw_client.post(
            "/api/v1/auth/login", json={"email": profile.email, "password": profile.password}
        ).status_code
        == 200
    )


def test_download_window_enforced_without_deleting_history(client):
    project, run, url, body, _, _, token = setup_delivery(client)
    run_once(
        client.app.state.engine,
        client.app.state.settings.scheduler_policy(),
        token,
        UUID(run["id"]),
        UUID(body["task_id"]),
        ControlledAgent(),
        sandbox(),
    )
    record = client.get(url).json()["items"][0]
    assert record["attempt"]["artifact_download_available"] is True
    path = f"/api/v1/projects/{project}/delivery-artifacts/{record['attempt']['artifact_id']}"
    assert client.get(path).status_code == 200
    # Isolated test clock via policy object; immutable artifact bytes are never rewritten.
    client.app.state.settings.artifact_download_days = -1
    result = client.get(path)
    assert result.status_code == 410
    after = client.get(url).json()["items"][0]
    assert after["attempt"]["artifact_download_available"] is False
    assert after["attempt"]["artifact_sha256"] == record["attempt"]["artifact_sha256"]
    assert after["attempt"]["state"] == "checks_passed"


def test_recovery_serializes_with_waiting_old_password_login(raw_client):
    engine = raw_client.app.state.engine
    profile = RegisterInput(
        email="recovery-race@example.com",
        display_name="Recovery race",
        password="Synthetic old password!",
    )
    with phase(engine) as db:
        account = change_account(db, profile)
    with TestClient(raw_client.app) as competing, ThreadPoolExecutor(max_workers=1) as pool:
        csrf(competing)

        def login_old_password():
            return competing.post(
                "/api/v1/auth/login",
                json={"email": profile.email, "password": "Synthetic old password!"},
            ).status_code

        with phase(engine) as db:
            holder_pid = db.scalar(text("SELECT pg_backend_pid()"))
            db.scalar(select(User).where(User.id == UUID(account["user_id"])).with_for_update())
            future = pool.submit(login_old_password)
            deadline = time.monotonic() + 3
            blocked = False
            # A separate autocommit observer avoids a cached statistics snapshot.
            # Tie the observed wait to this exact holder, not a textual query guess.
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as observer:
                while time.monotonic() < deadline:
                    blocked = bool(
                        observer.scalar(
                            text(
                                "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                                "AND :holder = ANY(pg_blocking_pids(pid)) AND wait_event_type='Lock'"
                            ),
                            {"holder": holder_pid},
                        )
                    )
                    if blocked:
                        break
                    assert not future.done(), "Login ended before the intended row-lock wait."
                    time.sleep(0.01)  # Bounded observation polling, not an expiry assumption.
            assert blocked, "The real login never reached the intended PostgreSQL row lock."
            profile.password = "Synthetic recovered password!"
            change_account(db, profile, user_id=UUID(account["user_id"]))
        assert future.result(timeout=6) == 401
    with phase(engine) as db:
        assert (
            db.scalar(select(AuthSession.id).where(AuthSession.user_id == UUID(account["user_id"])))
            is None
        )
    csrf(raw_client)
    assert (
        raw_client.post(
            "/api/v1/auth/login", json={"email": profile.email, "password": profile.password}
        ).status_code
        == 200
    )
