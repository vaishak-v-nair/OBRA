"""Local trusted delivery worker. Check/inspect never call a model or claim work."""

import argparse
import json
import signal
import threading
from pathlib import Path
from uuid import UUID

from orba.config import Settings
from orba.db import make_engine
from orba.delivery_models import DeliverySpec
from orba.delivery_sandbox import DockerSandbox
from orba.delivery_service import read_spec
from orba.delivery_worker import run_once
from orba.implementation_agent import GeminiImplementationAgent
from orba.transactions import phase


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    inspect = sub.add_parser("inspect")
    inspect.add_argument("--spec", required=True, type=UUID)
    execute = sub.add_parser("run-once")
    execute.add_argument("--spec", required=True, type=UUID)
    execute.add_argument("--credential-file", required=True, type=Path)
    execute.add_argument("--allow-paid", action="store_true")
    args = parser.parse_args()
    engine = None
    try:
        if args.command == "check":
            print(json.dumps(DockerSandbox().check()))
            return 0
        config = Settings()
        engine = make_engine(config.database_url)
        with phase(engine) as db:
            spec = db.get(DeliverySpec, args.spec)
            if not spec:
                raise ValueError("delivery_not_found")
            run_id, task_id = spec.run_id, spec.task_id
            if args.command == "inspect":
                # Operator-only command has DB authority; no credential or task body output.
                record = read_spec(db, spec)
                print(
                    json.dumps(
                        {
                            "spec_id": str(spec.id),
                            "spec_hash": spec.spec_hash,
                            "state": record["attempt"]["state"]
                            if record["attempt"]
                            else "approved",
                        }
                    )
                )
                return 0
        agent = GeminiImplementationAgent(config, allow_paid=args.allow_paid)
        token = args.credential_file.read_text(encoding="ascii").strip()
        stop = threading.Event()
        signal.signal(signal.SIGINT, lambda *_: stop.set())
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
        print(
            json.dumps(
                run_once(
                    engine,
                    config.scheduler_policy(),
                    token,
                    run_id,
                    task_id,
                    agent,
                    DockerSandbox(),
                    stop=stop,
                )
            )
        )
        return 0
    except Exception:  # noqa: BLE001 - trust boundary: discard private exception bodies
        # No arbitrary exceptions/provider bodies/private file paths in terminal reports.
        print(
            json.dumps(
                {
                    "status": "failed_or_uncertain",
                    "next_action": "Inspect the saved delivery before another attempt. No automatic retry was made.",
                }
            )
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
