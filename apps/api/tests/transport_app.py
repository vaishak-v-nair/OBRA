"""Guarded fault injection ONLY for unpaid browser regressions, never production.

Every faulted read first executes the real authenticated API/SQL read. The fixture
then truncates/delays/replaces its transport, never writes a PRD or fabricates approval.
"""

import asyncio
import re

from fastapi import Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict

from tests.no_generation_app import create_no_generation_app

PLAN_PATH = re.compile(r"/api/v1/projects/[0-9a-f-]{36}/pm-plans/[0-9a-f-]{36}")


class Fault(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    mode: str


def create_transport_app():
    app = create_no_generation_app()  # Refuses non-test DSNs and live opt-in.
    state = {"path": "", "mode": "none", "observed": 0, "mutations": 0}
    gate = asyncio.Event()

    @app.post("/__test/transport")
    async def configure(value: Fault):
        nonlocal gate
        if value.mode not in {"none", "http503", "truncated", "invalid_json", "delay"} or (
            value.mode != "none" and not PLAN_PATH.fullmatch(value.path)
        ):
            return JSONResponse(status_code=422, content={"error": "Invalid controlled fault"})
        gate.set()
        gate = asyncio.Event()
        state.update(path=value.path, mode=value.mode, observed=0, mutations=0)
        return {"execution_class": "controlled_transport_fault", **state}

    @app.get("/__test/transport")
    async def inspect():
        return {"execution_class": "controlled_transport_fault", **state}

    @app.post("/__test/transport/release")
    async def release():
        gate.set()
        return {"released": True}

    @app.middleware("http")
    async def fault_read(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path.startswith(
            "/api/v1/"
        ):
            state["mutations"] += 1
        response = await call_next(request)
        if not (
            request.method == "GET"
            and request.url.path == state["path"]
            and state["mode"] != "none"
            and response.status_code == 200
        ):
            return response
        mode, current_gate = state["mode"], gate
        state["observed"] += 1
        if mode == "delay":
            await current_gate.wait()
            return response
        # Consume the actual authorized body so its producer is not orphaned.
        async for _ in response.body_iterator:
            pass
        if mode == "http503":
            return JSONResponse(
                status_code=503,
                content={
                    "error": {
                        "code": "controlled_read_failure",
                        "message": "Controlled saved-plan read failure. Use Check status after recovery.",
                    }
                },
            )
        if mode == "invalid_json":
            return Response('{"incomplete":', media_type="application/json")

        async def incomplete():
            yield b'{"incomplete":'
            raise RuntimeError("Controlled response-body termination")

        return StreamingResponse(incomplete(), media_type="application/json")

    return app
