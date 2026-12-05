"""Expire an isolated test actor's sessions; never accepts a development DSN."""

import argparse
import os
from uuid import UUID

from sqlalchemy import text

from orba.db import make_engine
from scripts.test_database import guard_test_url


def expire(actor):
    target = os.environ.get("TEST_DATABASE_URL", "")
    guard_test_url(target)
    engine = make_engine(target)
    try:
        with engine.begin() as connection:
            count = connection.execute(
                text(
                    "UPDATE sessions SET expires_at=clock_timestamp()-interval '1 second' "
                    "WHERE user_id=:actor AND expires_at>clock_timestamp()"
                ),
                {"actor": actor},
            ).rowcount
        if count < 1:
            raise ValueError("No active isolated actor session was expired.")
        return count
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor", type=UUID, required=True)
    print(expire(parser.parse_args().actor))
