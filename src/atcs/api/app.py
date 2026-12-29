"""Dashboard server. Binds to 127.0.0.1 only (``atcs serve``).

Commands go in by POST, state comes out over one WebSocket. No request waits for the simulation.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from atcs.api import catalog, results
from atcs.api.session import Session
from atcs.seeds import SPLIT_SIZE

WEB = Path("web/dist")
LOCAL_HOSTS = ["127.0.0.1", "localhost"]


class StartBody(BaseModel):
    scenario: str
    controller: str = "actuated"
    # training seeds only: validation and test seeds are never watched before the final results
    seed: int = Field(0, ge=0, lt=SPLIT_SIZE)

    @field_validator("scenario")
    @classmethod
    def _scenario(cls, v: str) -> str:
        if v not in catalog.scenarios():
            raise ValueError("unknown scenario")
        return v

    @field_validator("controller")
    @classmethod
    def _controller(cls, v: str) -> str:
        if v not in catalog.controllers():
            raise ValueError("unknown controller")
        return v


class SpeedBody(BaseModel):
    value: float = Field(ge=0.5, le=100)


class AccidentBody(BaseModel):
    edge: str | None = None
    duration: float = Field(600, ge=10, le=7200)


class HoldBody(BaseModel):
    tls: str
    phase: int = Field(ge=0)


class AutoBody(BaseModel):
    tls: str


class WebFiles(StaticFiles):
    """Browsers ask for a newer version each time; otherwise an old page can meet a new server."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(web: Path = WEB) -> FastAPI:
    session = Session()

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await asyncio.to_thread(session.close)

    app = FastAPI(title="Traffic signal control", lifespan=lifespan)
    app.state.session = session
    # Refuses other Host headers, so a web page cannot reach the server by DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[*LOCAL_HOSTS, "testserver"])

    def send(op: str, **args: Any) -> dict[str, bool]:
        try:
            session.send(op, **args)
        except RuntimeError as e:
            raise HTTPException(409, str(e)) from e
        return {"queued": True}

    @app.get("/api/catalog")
    def get_catalog() -> dict[str, Any]:
        rows = []
        for sid, s in catalog.scenarios().items():
            name = catalog.scenario_spec(sid).name
            tuned = {c: catalog.controller_params(name, c)[1] for c in catalog.controllers()}
            rows.append({"id": sid, "label": s["label"], "group": s["group"], "tuned": tuned})
        ctrls = [{"id": k, "label": v} for k, v in catalog.controllers().items()]
        return {"scenarios": rows, "controllers": ctrls, "max_seed": SPLIT_SIZE - 1}

    @app.get("/api/network")
    def get_network(scenario: str) -> dict[str, Any]:
        if scenario not in catalog.scenarios():
            raise HTTPException(404, "unknown scenario")
        return catalog.network(scenario)

    @app.get("/api/basemap")
    def get_basemap(scenario: str) -> dict[str, Any] | None:
        if scenario not in catalog.scenarios():
            raise HTTPException(404, "unknown scenario")
        return catalog.basemap(scenario)

    @app.get("/api/sim")
    def get_state() -> dict[str, Any]:
        return session.state()

    @app.post("/api/sim/start", status_code=202)
    def start(body: StartBody) -> dict[str, bool]:
        return send("start", config=body.model_dump())

    @app.post("/api/sim/pause", status_code=202)
    def pause() -> dict[str, bool]:
        return send("pause")

    @app.post("/api/sim/resume", status_code=202)
    def resume() -> dict[str, bool]:
        return send("resume")

    @app.post("/api/sim/reset", status_code=202)
    def reset() -> dict[str, bool]:
        return send("reset")

    @app.post("/api/sim/speed", status_code=202)
    def speed(body: SpeedBody) -> dict[str, bool]:
        return send("speed", value=body.value)

    @app.post("/api/sim/accident", status_code=202)
    def accident(body: AccidentBody) -> dict[str, bool]:
        return send("accident", **body.model_dump())

    @app.post("/api/sim/emergency", status_code=202)
    def emergency() -> dict[str, bool]:
        return send("emergency")

    @app.post("/api/sim/hold", status_code=202)
    def hold(body: HoldBody) -> dict[str, bool]:
        return send("hold", **body.model_dump())

    @app.post("/api/sim/auto", status_code=202)
    def auto(body: AutoBody) -> dict[str, bool]:
        return send("auto", **body.model_dump())

    @app.get("/api/results")
    def list_results() -> list[dict[str, str]]:
        return [
            {"id": k, "name": k.split(":", 1)[1], "source": v["source"]}
            for k, v in results.discover().items()
        ]

    @app.get("/api/results/{rid}")
    def get_result(rid: str) -> dict[str, Any]:
        entry = results.discover().get(rid)
        if entry is None:
            raise HTTPException(404, "unknown result")
        return results.table(entry)

    @app.websocket("/ws")
    async def ws(sock: WebSocket) -> None:
        origin = sock.headers.get("origin")
        if origin is not None and origin.split("://")[-1].rsplit(":", 1)[0] not in LOCAL_HOSTS:
            await sock.close(1008)
            return
        await sock.accept()

        async def push() -> None:
            seen = -1
            while True:
                if session.seq != seen:
                    seen = session.seq
                    await sock.send_text(session.latest)
                await asyncio.sleep(0.05)

        task = asyncio.create_task(push())
        try:
            while True:  # nothing is expected from the client; this notices the disconnect
                await sock.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
                await task

    if web.exists():
        app.mount("/", WebFiles(directory=web, html=True), name="web")
    return app
