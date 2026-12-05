"""Readiness rejects incomplete schemas without altering the migrated public schema."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from orba.config import Settings
from orba.db import Base, get_session, make_engine
from orba.main import create_app
from scripts.test_database import guard_test_url
from tests.conftest import TEST_DATABASE_URL

# These runtime tables were omitted from the original pre-human-control probe.
REQUIRED_COLUMNS = [
    ("approval_policies", "rules"),
    ("run_policy_assignments", "policy_version"),
    ("dispatch_approvals", "expires_at"),
    ("approval_decisions", "expected_revision"),
    ("reconciliation_cases", "effects_unknown"),
    ("reconciliation_decisions", "risk_acknowledged"),
    ("human_mutation_receipts", "response"),
    ("lease_approval_records", "policy_version"),
    ("delivery_specs", "contract"),
    ("delivery_attempts", "source"),
    ("delivery_events", "details"),
    ("delivery_artifacts", "body"),
]


@pytest.fixture
def schema_health_client(migrated_database):
    guard_test_url(TEST_DATABASE_URL)
    engine = make_engine(TEST_DATABASE_URL)
    app = create_app(Settings(database_url=TEST_DATABASE_URL))
    schema = "readiness_" + uuid4().hex
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(text(f'CREATE SCHEMA "{schema}"'))
                connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                # Copy only real migrated column definitions, never public data,
                # constraints or triggers. Public is excluded from search_path.
                for table in Base.metadata.tables.values():
                    connection.execute(
                        text(f'CREATE TABLE "{table.name}" (LIKE public."{table.name}")')
                    )
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:

                    def isolated_session():
                        yield session

                    app.dependency_overrides[get_session] = isolated_session
                    # Readiness needs no lifespan task; do not run reconciliation.
                    client = TestClient(app)
                    try:
                        yield client, connection
                    finally:
                        client.close()
            finally:
                transaction.rollback()
    finally:
        app.dependency_overrides.clear()
        app.state.engine.dispose()
        engine.dispose()


def assert_schema_unavailable(client):
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "database_unavailable",
            "message": "Database unavailable. Try again shortly.",
        }
    }
    assert client.get("/health/live").json() == {"status": "alive"}


def test_readiness_accepts_current_schema_without_rows(schema_health_client):
    client, _ = schema_health_client
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


@pytest.mark.parametrize("table,column", REQUIRED_COLUMNS)
def test_readiness_rejects_missing_runtime_table(schema_health_client, table, column):
    client, connection = schema_health_client
    connection.execute(text(f'ALTER TABLE "{table}" RENAME TO "unavailable_{table}"'))
    assert_schema_unavailable(client)


@pytest.mark.parametrize("table,column", REQUIRED_COLUMNS)
def test_readiness_rejects_missing_runtime_column(schema_health_client, table, column):
    client, connection = schema_health_client
    connection.execute(
        text(f'ALTER TABLE "{table}" RENAME COLUMN "{column}" TO "unavailable_{column}"')
    )
    assert_schema_unavailable(client)
