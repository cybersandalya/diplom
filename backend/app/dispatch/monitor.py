"""Данные реестра Mock. Потребление физического узла здесь не измеряется."""

import csv
from io import StringIO
from time import time

from sqlalchemy import func, select

from .processes import OFFLINE
from .pool import usage


def snapshot(state):
    t = state.tables
    q = t["requests"]
    with state.engine.connect() as conn:
        saved = conn.execute(
            select(t["dispatch_state"]).with_for_update(read=True)
        ).one()
        holds = {h.slot: h for h in conn.execute(select(t["reservations"]))}
        workers = conn.execute(select(t["workers"]).order_by(t["workers"].c.slot)).all()
        counts = dict(
            conn.execute(select(q.c.status, func.count()).group_by(q.c.status)).all()
        )
    cpu, ram = usage(holds.values())
    distributed = state.dispatcher.distributed
    slots = []
    for worker in workers:
        hold = holds.get(worker.slot)
        age = (
            max(0, int(time()) - worker.heartbeat)
            if distributed and worker.heartbeat
            else None
        )
        slots.append(
            dict(
                slot=worker.slot,
                online=not distributed or (age is not None and age < OFFLINE),
                age=age,
                request=hold.request_id if hold else None,
                cpu=hold.cpu if hold else 0,
                ram=hold.ram if hold else 0,
            )
        )
    return dict(
        distributed=distributed,
        counts=counts,
        slots=slots,
        cpu=cpu,
        ram=ram,
        limit=saved.spec["ram"] if saved.spec else None,
        policy=saved.spec["policy"] if saved.spec else None,
    )


def assignments_csv(state):
    t = state.tables
    a, q = t["assignments"], t["requests"]
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "mode",
            "request_id",
            "batch",
            "slot",
            "position",
            "policy",
            "status",
            "cpu",
            "ram_gib",
            "ram_limit_gib",
            "started_utc",
        ]
    )
    with state.engine.connect() as conn:
        for row in conn.execute(
            select(a, q.c.profile, q.c.status)
            .join(q)
            .order_by(a.c.started, a.c.request_id)
        ):
            writer.writerow(
                [
                    "mock",
                    row.request_id,
                    row.batch,
                    row.slot,
                    row.position,
                    row.policy,
                    row.status,
                    row.profile["cpu"],
                    row.profile["ram"],
                    row.ram_limit,
                    row.started.isoformat(),
                ]
            )
    return output.getvalue()
