"""Экспорт агрегатов только во внутреннюю сеть Compose."""

from contextlib import asynccontextmanager
from types import SimpleNamespace

from fastapi import FastAPI, Response
from sqlalchemy import MetaData

from .app.database import database
from .app.dispatch.monitor import snapshot


@asynccontextmanager
async def lifespan(app):
    engine = database()
    try:
        meta = MetaData()
        meta.reflect(
            engine, only=["requests", "reservations", "workers", "dispatch_state"]
        )
        app.state.engine = engine
        app.state.tables = meta.tables
        app.state.dispatcher = SimpleNamespace(distributed=True)
        yield
    finally:
        engine.dispose()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def render(view):
    lines = [
        f"infraflow_reserved_vcpu {view['cpu']}",
        f"infraflow_reserved_ram_gib {view['ram']}",
        f"infraflow_batch_active {int(bool(view['policy']))}",
    ]
    for slot in view["slots"]:
        lines.append(
            f'infraflow_worker_online{{slot="{slot["slot"]}"}} {int(slot["online"])}'
        )
    for status in (
        "PENDING_APPROVAL",
        "QUEUED",
        "RUNNING",
        "COMPLETED",
        "FAILED",
        "CANCELLED",
        "REJECTED",
    ):
        lines.append(
            f'infraflow_orders{{status="{status}"}} {view["counts"].get(status, 0)}'
        )
    return "\n".join(lines) + "\n"


@app.get("/metrics")
def metrics():
    return Response(render(snapshot(app.state)), media_type="text/plain; version=0.0.4")
