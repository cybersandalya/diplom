"""Обмен между планировщиком и исполнителями через общий пул БД."""

from time import monotonic, time
from types import SimpleNamespace
from uuid import uuid4

from scheduling.policies import Config, Worker, choose
from sqlalchemy import func, select

from .pool import free, lock_pool, reserve, usage
from .runtime import Batch, SPEED, to_job

OFFLINE = 20
ACCEPT = 15
HEARTBEAT = 5


def actor(saved):
    return SimpleNamespace(id=saved.owner)


class Scheduler:
    def __init__(self, dispatcher):
        self.dispatcher = dispatcher
        self.batch = None

    def tick(self):
        d = self.dispatcher
        t = d.state.tables
        with d.state.engine.begin() as conn:
            saved = lock_pool(conn, t)
            if not saved.batch or not saved.distributed:
                return
            now = int(time())
            spec = Batch.model_validate(saved.spec)
            if saved.batch != self.batch:
                self.batch = saved.batch
                self.start = monotonic() - saved.elapsed / SPEED
            elapsed = max(saved.elapsed, int((monotonic() - self.start) * SPEED))
            workers = {
                w.slot: w.instance
                for w in conn.execute(select(t["workers"]))
                if w.instance and now - w.heartbeat < OFFLINE
            }
            orders = {r.id: r for r in conn.execute(d.orders(actor(saved), spec))}
            holds = []
            for h in conn.execute(select(t["reservations"])).all():
                if h.batch != saved.batch or h.request_id not in orders:
                    raise RuntimeError("Резерв вне активного набора")
                row = orders[h.request_id]
                alive = workers.get(h.slot) == h.instance
                if row.status == "RUNNING" and not alive:
                    # Только Mock. Внешний провайдер требовал бы сверки результата.
                    message = "Потерян Worker Mock. Повторный запуск запрещён."
                    d.transition(
                        conn,
                        t,
                        row.id,
                        actor(saved),
                        "RUNNING",
                        "FAILED",
                        message,
                        result={"message": message, "code": "WORKER_LOST"},
                    )
                elif row.status == "RUNNING" or (
                    row.status == "QUEUED" and alive and h.deadline > now
                ):
                    holds.append(h)
                    continue
                free(conn, t, row.id)

            occupied = {h.slot for h in holds}
            taken = {h.request_id for h in holds}
            pending = [
                to_job(r)
                for r in orders.values()
                if r.status == "QUEUED" and r.id not in taken
            ]
            if not holds and not pending:
                d.release(conn, saved.batch)
                return
            choice = choose(
                spec.policy,
                pending,
                [Worker(i) for i in workers if i not in occupied],
                elapsed,
                usage(holds),
                Config(ram=spec.ram),
            )
            if not choice:
                return
            job, worker = choice
            a = t["assignments"]
            last = (
                conn.scalar(
                    select(func.max(a.c.position)).where(a.c.batch == saved.batch)
                )
                or 0
            )
            position = max([last] + [h.position for h in holds]) + 1
            reserve(
                conn,
                t,
                saved,
                job,
                worker.id,
                position,
                elapsed,
                workers[worker.id],
                now + ACCEPT,
            )
            return worker.id


class Executor:
    def __init__(self, dispatcher, slot):
        self.d = dispatcher
        self.slot = slot
        self.instance = str(uuid4())

    def beat(self):
        t = self.d.state.tables
        w = t["workers"]
        with self.d.state.engine.begin() as conn:
            lock_pool(conn, t)
            row = conn.execute(select(w).where(w.c.slot == self.slot)).one()
            now = int(time())
            # Даже тот же процесс после длинной паузы не продлевает старый резерв.
            if row.instance == self.instance and now - row.heartbeat >= OFFLINE:
                self.instance = str(uuid4())
            if (
                row.instance
                and row.instance != self.instance
                and now - row.heartbeat < OFFLINE
            ):
                return False
            conn.execute(
                w.update()
                .where(w.c.slot == self.slot)
                .values(instance=self.instance, heartbeat=now)
            )
            return True

    def take(self):
        d = self.d
        t = d.state.tables
        with d.state.engine.begin() as conn:
            saved = lock_pool(conn, t)
            if not saved.distributed:
                return
            h = self.owned(conn, saved)
            if not h or h.deadline <= int(time()):
                return
            spec = Batch.model_validate(saved.spec)
            user = actor(saved)
            req = t["requests"]
            row = conn.execute(
                d.orders(user, spec).where(req.c.id == h.request_id)
            ).one()
            if row.status != "QUEUED":
                return
            job = to_job(row)
            d.accept(conn, job, Worker(self.slot), user, spec, saved.batch, h.position)
            return job

    def owned(self, conn, saved):
        t = self.d.state.tables
        h, w = t["reservations"], t["workers"]
        return conn.execute(
            select(h)
            .join(w)
            .where(
                h.c.slot == self.slot,
                h.c.batch == saved.batch,
                h.c.instance == self.instance,
                w.c.instance == self.instance,
                w.c.heartbeat > int(time()) - OFFLINE,
            )
        ).first()

    def finish(self, job, status, result):
        d = self.d
        t = d.state.tables
        with d.state.engine.begin() as conn:
            saved = lock_pool(conn, t)
            h = self.owned(conn, saved)
            if not h or h.request_id != job.id:
                return False
            d.transition(
                conn,
                t,
                job.id,
                actor(saved),
                "RUNNING",
                status,
                result["message"],
                result=result,
            )
            free(conn, t, job.id)
            return True
