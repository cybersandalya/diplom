from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from scheduling.policies import Config, Job
from scheduling.simulation import compare
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .portal import lifespan, router

app = FastAPI(
    title="InfraFlow • Портал и моделирование", version="0.2.0", lifespan=lifespan
)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
app.include_router(router)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    # Не возвращаем введённый пароль в ошибке валидации.
    return JSONResponse(
        status_code=422,
        content={"detail": "Проверьте заполнение полей и допустимые значения."},
    )


Limit = Annotated[int, Field(ge=1, le=128)]
Weight = Annotated[float, Field(ge=0, le=10)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Request(Input):
    id: int = Field(ge=1, le=999999)
    service: Literal["VM", "PostgreSQL", "Docker", "Git", "Linux"]
    arrival: int = Field(ge=0, le=86400)
    priority: int = Field(ge=1, le=5)
    estimate: int = Field(ge=1, le=3600)
    cpu: Limit
    ram: Limit
    sla: int = Field(ge=1, le=86400)


class Settings(Input):
    cpu: Limit = 8
    ram: Limit = 12
    alpha: Weight = 1
    beta: Weight = 1
    gamma: Weight = 1
    delta: Weight = 1
    max_wait: int = Field(default=90, ge=1, le=86400)
    reference: int = Field(default=120, ge=1, le=3600)


class Experiment(Input):
    jobs: list[Request] = Field(min_length=1, max_length=200)
    settings: Settings = Field(default_factory=Settings)
    workers: int = Field(2, ge=1, le=4)
    seed: int = Field(42, ge=0, le=999999)
    variation: int = Field(0, ge=0, le=90)


@app.post("/api/compare")
def run(experiment: Experiment):
    try:
        return compare(
            [Job(**j.model_dump()) for j in experiment.jobs],
            Config(**experiment.settings.model_dump()),
            experiment.workers,
            experiment.seed,
            experiment.variation,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
