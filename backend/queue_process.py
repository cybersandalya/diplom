"""Точки входа отдельных процессов Mock для Docker Compose."""

import argparse
import logging
import os
import signal
from threading import Event
from time import monotonic
from types import SimpleNamespace

from sqlalchemy import MetaData

from .app.automation.mock import simulate
from .app.database import database
from .app.dispatch.processes import Executor, Scheduler, HEARTBEAT
from .app.dispatch.runtime import Dispatcher, SPEED
from .app.portal import transition, utc


class Signals:
    """Redis ускоряет пробуждение. Номера и параметры заданий читаются только из БД."""

    def __init__(self, slot):
        self.slot = slot
        self.client = None
        self.listener = None
        self.retry = 0

    def poll(self, stop, target=None):
        host = os.getenv("INFRAFLOW_REDIS")
        if not host or monotonic() < self.retry:
            if self.slot:
                stop.wait(0.5)
            return
        from redis import Redis, RedisError

        try:
            if not self.client:
                self.client = Redis(
                    host=host, socket_timeout=0.75, socket_connect_timeout=0.5
                )
                if self.slot:
                    self.listener = self.client.pubsub(ignore_subscribe_messages=True)
                    self.listener.subscribe(f"mock.{self.slot}")
            if self.slot:
                self.listener.get_message(timeout=0.5)
            elif target:
                self.client.publish(f"mock.{target}", "wake")
        except (RedisError, OSError):
            logging.warning("Redis недоступен. Продолжаем опрос БД.")
            if self.listener:
                self.listener.close()
            if self.client:
                self.client.close()
            self.client = self.listener = None
            self.retry = monotonic() + 10


def loop(d, slot, stop):
    bus = Signals(slot)
    if slot is None:
        scheduler = Scheduler(d)
        while not stop.is_set():
            target = scheduler.tick()
            if target:
                bus.poll(stop, target)
            else:
                stop.wait(0.2)
        return
    worker = Executor(d, slot)
    next_beat = 0

    def wait(seconds):
        nonlocal next_beat
        end = monotonic() + seconds
        while not stop.is_set():
            if monotonic() >= next_beat:
                if not worker.beat():
                    return True
                next_beat = monotonic() + HEARTBEAT
            if end <= monotonic():
                return False
            stop.wait(max(0, min(end, next_beat) - monotonic()))
        return True

    while not stop.is_set():
        if wait(0):
            stop.wait(1)
            continue
        job = worker.take()
        if job:
            worker.finish(job, *simulate(job, SPEED, wait))
        else:
            bus.poll(stop)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--slot", type=int, choices=[1, 2])
    args = parser.parse_args()
    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    engine = database()
    try:
        if engine.dialect.name != "postgresql":
            raise RuntimeError("Отдельные процессы требуют PostgreSQL")
        meta = MetaData()
        meta.reflect(
            engine,
            only=[
                "requests",
                "events",
                "assignments",
                "workers",
                "reservations",
                "dispatch_state",
            ],
        )
        d = Dispatcher(
            SimpleNamespace(engine=engine, tables=meta.tables), transition, utc
        )
        try:
            loop(d, args.slot, stop)
        finally:
            d.close()
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
