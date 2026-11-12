"""Local operator account provisioning/recovery. No public recovery endpoint or secret output."""

import argparse
import json
from pathlib import Path
from uuid import UUID

from sqlalchemy import select, update

from orba.config import Settings
from orba.db import make_engine
from orba.models import AuthSession, User
from orba.schemas import RegisterInput
from orba.security import audit, passwords
from orba.transactions import db_now, phase

ROOT = Path(__file__).resolve().parents[3]


def change_account(db, profile: RegisterInput, *, user_id: UUID | None = None):
    """The operator must verify identity out of band before recovery. No implicit replacement."""
    if user_id is None:
        if db.scalar(select(User.id).where(User.email == profile.email)):
            raise ValueError("account_already_exists")
        user = User(
            email=str(profile.email),
            display_name=profile.display_name,
            password_hash=passwords.hash(profile.password),
        )
        db.add(user)
        db.flush()
        action = "operator_account_created"
    else:
        # Match session -> user locking. The final UPDATE below also catches a
        # session committed by an earlier login while this command waited.
        db.scalars(
            select(AuthSession)
            .where(AuthSession.user_id == user_id)
            .order_by(AuthSession.id)
            .with_for_update()
        ).all()
        user = db.scalar(select(User).where(User.id == user_id).with_for_update())
        if user is None or user.email != profile.email or user.status != "active":
            raise ValueError("account_identity_mismatch")
        user.password_hash = passwords.hash(profile.password)
        db.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=db_now(db))
        )
        action = "operator_account_recovered"
    audit(action, user.id)
    return {"user_id": str(user.id), "action": action, "sessions_revoked": user_id is not None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["create", "recover"])
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--password-file", type=Path, required=True)
    parser.add_argument("--user-id", type=UUID)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    engine = None
    try:
        path = args.password_file.resolve()
        if path.is_relative_to(ROOT) or not path.is_file() or path.stat().st_size > 1024:
            raise ValueError("private_file_required")
        if not args.apply or ((args.action == "recover") != (args.user_id is not None)):
            raise ValueError("explicit_action_required")
        profile = RegisterInput(
            email=args.email,
            display_name=args.name,
            password=path.read_text(encoding="utf8").removesuffix("\n"),
        )
        engine = make_engine(Settings().database_url)
        with phase(engine) as db:
            result = change_account(db, profile, user_id=args.user_id)
        print(json.dumps(result))
        return 0
    except Exception:  # noqa: BLE001 - never print private inputs/SQL/validation exceptions
        print(json.dumps({"status": "not_confirmed", "category": "operator_account_action_failed"}))
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
