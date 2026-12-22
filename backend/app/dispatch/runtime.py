"""Одна явно запущенная очередь на локальный процесс API, два слота mock."""

import logging
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from threading import Event, Lock
from time import monotonic
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from scheduling.policies import Config, Job, Policy, Worker, choose
from sqlalchemy import select

log = logging.getLogger(__name__)
SPEED = 10


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy: Policy
    ram: Literal[6, 12] = 12
    ids: list[Annotated[int, Field(strict=True, ge=1, le=2147483647)]] = Field(
        min_length=1, max_length=50
    )


def to_job(row):
    p = row.profile
    return Job(
        row.id, p["code"], 0, p["priority"], p["estimate"], p["cpu"], p["ram"], p["sla"]
    )


class Dispatcher:
    def __init__(self, state, transition, utc):
        self.state = state
        self.transition = transition
        self.utc = utc
        self.guard = Lock()
        self.stopping = Event()
        self.controller = ThreadPoolExecutor(1, thread_name_prefix="dispatch")
        self.active = None

    def close(self):
        self.stopping.set()
        self.controller.shutdown(wait=True)

    def start(self, user, spec):
        table = self.state.tables["requests"]
        with self.guard:
            if self.active or self.stopping.is_set():
                raise HTTPException(409, "Пул занят. Дождитесь окончания запуска.")
            with self.state.engine.connect() as conn:
                rows = (
                    conn.execute(
                        select(table).where(
                            table.c.owner == user.id,
                            table.c.mode == "mock",
                            table.c.status == "QUEUED",
                            table.c.id.in_(spec.ids),
                        )
                    )
                    .mappings()
                    .all()
                )
            if len(rows) != len(spec.ids):
                raise HTTPException(
                    409, "Обновите список. Нужны разные заявки Mock из вашей очереди."
                )
            batch = str(uuid4())
            self.active = {
                "owner": user.id,
                "batch": batch,
                "ids": spec.ids,
                "policy": spec.policy.value,
                "ram": spec.ram,
            }
            self.controller.submit(
                self.run, batch, user, spec, [to_job(row) for row in rows]
            )
            return {"batch": batch}

    def run(self, batch, user, spec, pending):
        start = monotonic()
        config = Config(ram=spec.ram)
        running = {}
        position = 0
        try:
            with ThreadPoolExecutor(2, thread_name_prefix="mock") as pool:
                while (pending or running) and not self.stopping.is_set():
                    for future in list(running):
                        if future.done():
                            future.result()
                            del running[future]
                    if not pending and not running:
                        break
                    busy = {w.id for _, w in running.values()}
                    free = [Worker(i) for i in (1, 2) if i not in busy]
                    used = (
                        sum(j.cpu for j, _ in running.values()),
                        sum(j.ram for j, _ in running.values()),
                    )
                    decision = choose(
                        spec.policy,
                        pending,
                        free,
                        int((monotonic() - start) * SPEED),
                        used,
                        config,
                    )
                    if decision:
                        job, worker = decision
                        pending.remove(job)
                        try:
                            self.claim(job, worker, user, spec, batch, position + 1)
                        except HTTPException as exc:
                            if exc.status_code == 409:
                                continue  # владелец успел отменить до захвата
                            raise
                        position += 1
                        running[pool.submit(self.execute, job, user)] = (job, worker)
                    elif running:
                        wait(running, return_when=FIRST_COMPLETED)
                    else:
                        raise ValueError("Нет допустимой заявки для пустого пула")
        except Exception:
            log.exception("Остановка очереди %s", batch)
        finally:
            with self.guard:
                self.active = None

    def claim(self, job, worker, user, spec, batch, position):
        t = self.state.tables
        note = f"{spec.policy.value} · W{worker.id} · выбор №{position} · {job.cpu} vCPU, {job.ram} ГиБ · Mock ×{SPEED}"
        with self.state.engine.begin() as conn:
            self.transition(conn, t, job.id, user, "QUEUED", "RUNNING", note)
            conn.execute(
                t["assignments"]
                .insert()
                .values(
                    request_id=job.id,
                    batch=batch,
                    slot=worker.id,
                    policy=spec.policy.value,
                    position=position,
                    ram_limit=spec.ram,
                    started=self.utc(),
                )
            )

    def execute(self, job, user):
        interrupted = self.stopping.wait(job.estimate / SPEED)
        status = "FAILED" if interrupted else "COMPLETED"
        message = (
            "Выполнение прервано остановкой стенда"
            if interrupted
            else "Mock завершён. Ресурс не выделялся."
        )
        with self.state.engine.begin() as conn:
            self.transition(
                conn,
                self.state.tables,
                job.id,
                user,
                "RUNNING",
                status,
                message,
                result={"message": message},
            )
