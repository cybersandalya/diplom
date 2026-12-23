"""Все изменения общего пула проходят под блокировкой строки dispatch_state."""

from sqlalchemy import select


def lock_pool(conn, tables):
    pool = tables["dispatch_state"]
    if conn.dialect.name == "sqlite":
        # SQLite не поддерживает FOR UPDATE. Берём блокировку записи до чтения.
        conn.execute(pool.update().values(elapsed=pool.c.elapsed))
    return conn.execute(select(pool).with_for_update()).one()


def usage(rows):
    return sum(r.cpu for r in rows), sum(r.ram for r in rows)


def reserve(
    conn, tables, saved, job, slot, position, now, instance="local", deadline=0
):
    """Вызывается под lock_pool. Повторно проверяем реальные остатки."""
    table = tables["reservations"]
    rows = conn.execute(select(table)).all()
    cpu, ram = usage(rows)
    if (
        job.id not in saved.spec["ids"]
        or any(r.slot == slot or r.request_id == job.id for r in rows)
        or cpu + job.cpu > 8
        or ram + job.ram > saved.spec["ram"]
    ):
        raise RuntimeError("Конфликт резерва пула Mock")
    conn.execute(
        table.insert().values(
            slot=slot,
            request_id=job.id,
            batch=saved.batch,
            cpu=job.cpu,
            ram=job.ram,
            position=position,
            instance=instance,
            deadline=deadline,
        )
    )
    conn.execute(tables["dispatch_state"].update().values(elapsed=now))


def free(conn, tables, rid):
    table = tables["reservations"]
    conn.execute(table.delete().where(table.c.request_id == rid))
