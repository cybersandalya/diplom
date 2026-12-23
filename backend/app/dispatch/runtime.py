"""Общий приём запуска и встроенный режим двух потоков Mock."""

import logging
import os
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from threading import Event, Lock
from time import monotonic
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from scheduling.policies import Config, Job, Policy, Worker, choose
from sqlalchemy import null, select

from ..automation.mock import simulate
from .pool import free, lock_pool, reserve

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
        self.distributed = os.getenv("INFRAFLOW_WORKERS") == "1"
        self.active = None
        self.store = state.tables["dispatch_state"]

    def current(self):
        if not self.distributed:
            return self.active
        with self.state.engine.connect() as conn:
            saved = conn.execute(select(self.store)).one()
            if saved.batch:
                return {"owner": saved.owner, "batch": saved.batch, **saved.spec}
        return None

    def close(self):
        with self.guard:
            self.stopping.set()
        self.controller.shutdown(wait=True)

    def orders(self, user, spec):
        table = self.state.tables["requests"]
        return select(table).where(
            table.c.owner == user.id,
            table.c.mode == "mock",
            table.c.id.in_(spec.ids),
        )

    def start(self, user, spec):
        with self.guard:
            if self.active or self.stopping.is_set():
                raise HTTPException(409, "Пул занят. Дождитесь окончания запуска.")
            batch = str(uuid4())
            with self.state.engine.begin() as conn:
                # Условное обновление резервирует единственный пул до ответа 202.
                changed = conn.execute(
                    self.store.update()
                    .where(self.store.c.batch.is_(None))
                    .values(
                        batch=batch,
                        owner=user.id,
                        spec=spec.model_dump(mode="json"),
                        distributed=self.distributed,
                    )
                )
                if changed.rowcount != 1:
                    raise HTTPException(409, "Пул занят сохранённым запуском.")
                rows = conn.execute(self.orders(user, spec)).all()
                if len(rows) != len(spec.ids) or any(
                    r.status != "QUEUED" for r in rows
                ):
                    raise HTTPException(
                        409,
                        "Обновите список. Нужны разные заявки Mock из вашей очереди.",
                    )
                pending = [to_job(row) for row in rows]
            if not self.distributed:
                self.launch(batch, user, spec, pending, 0, 0)
            return {"batch": batch}

    def restore(self):
        """Вызывается до приёма запросов, когда прежний процесс уже остановлен."""
        t = self.state.tables
        assignments = t["assignments"]
        with self.state.engine.begin() as conn:
            saved = lock_pool(conn, t)
            if saved.batch and saved.distributed != self.distributed:
                raise RuntimeError("Завершите запуск в прежнем режиме Workers")
            if self.distributed:
                return
            if saved.batch is None:
                return
            spec = Batch.model_validate(saved.spec)
            users = t["users"]
            user = conn.execute(
                select(users.c.id).where(users.c.id == saved.owner)
            ).one()
            positions = dict(
                conn.execute(
                    select(assignments.c.request_id, assignments.c.position).where(
                        assignments.c.batch == saved.batch
                    )
                )
                .tuples()
                .all()
            )
            pending = []
            for row in conn.execute(self.orders(user, spec)).all():
                if row.status == "QUEUED":
                    pending.append(to_job(row))
                elif row.status == "RUNNING" and row.id in positions:
                    message = (
                        "Mock прерван аварийной остановкой API. Повтор не выполнялся."
                    )
                    self.transition(
                        conn,
                        t,
                        row.id,
                        user,
                        "RUNNING",
                        "FAILED",
                        message,
                        result={"message": message},
                    )
            holds = t["reservations"]
            conn.execute(holds.delete().where(holds.c.batch == saved.batch))
            if not pending:
                self.release(conn, saved.batch)
                return
        self.launch(
            saved.batch,
            user,
            spec,
            pending,
            max(positions.values(), default=0),
            saved.elapsed,
        )

    def release(self, conn, batch):
        conn.execute(
            self.store.update()
            .where(self.store.c.batch == batch)
            .values(batch=None, owner=None, spec=null(), elapsed=0, distributed=False)
        )

    def launch(self, batch, user, spec, pending, position, elapsed):
        self.active = {"owner": user.id, "batch": batch, **spec.model_dump(mode="json")}
        self.controller.submit(self.run, batch, user, spec, pending, position, elapsed)

    def run(self, batch, user, spec, pending, position, elapsed):
        start = monotonic()
        config = Config(ram=spec.ram)
        running = {}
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
                    now = elapsed + int((monotonic() - start) * SPEED)
                    decision = choose(
                        spec.policy,
                        pending,
                        free,
                        now,
                        used,
                        config,
                    )
                    if decision:
                        if self.stopping.is_set():
                            break
                        job, worker = decision
                        pending.remove(job)
                        try:
                            self.claim(
                                job, worker, user, spec, batch, position + 1, now
                            )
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
                # При остановке или исключении оставляем снимок для восстановления.
                if not pending and not running:
                    with self.state.engine.begin() as conn:
                        self.release(conn, batch)
        except Exception:
            log.exception("Остановка очереди %s", batch)
        finally:
            with self.guard:
                self.active = None

    def claim(self, job, worker, user, spec, batch, position, now):
        t = self.state.tables
        with self.state.engine.begin() as conn:
            saved = lock_pool(conn, t)
            if saved.batch != batch or saved.distributed:
                raise RuntimeError("Запуск уже закрыт")
            reserve(conn, t, saved, job, worker.id, position, now)
            self.accept(conn, job, worker, user, spec, batch, position)

    def accept(self, conn, job, worker, user, spec, batch, position):
        t = self.state.tables
        note = f"{spec.policy.value} · W{worker.id} · выбор №{position} · {job.cpu} vCPU, {job.ram} ГиБ · Mock ×{SPEED}"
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
        status, result = simulate(job, SPEED, self.stopping.wait)
        with self.state.engine.begin() as conn:
            lock_pool(conn, self.state.tables)
            free(conn, self.state.tables, job.id)
            self.transition(
                conn,
                self.state.tables,
                job.id,
                user,
                "RUNNING",
                status,
                result["message"],
                result=result,
            )
