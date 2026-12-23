from math import ceil
from random import Random
from statistics import mean, median
from time import perf_counter_ns

import simpy

from .policies import Config, Job, Policy, Worker, choose


def simulate(
    jobs: list[Job],
    durations: dict[int, int],
    cfg: Config,
    workers: list[Worker],
    policy: Policy,
) -> dict:
    """События с одним временем обрабатываются до следующего назначения."""
    env = simpy.Environment()
    queue = []
    active = {}
    schedule = []
    times = []

    def arrive(job):
        yield env.timeout(job.arrival)
        queue.append(job)

    def perform(job, worker):
        yield env.timeout(durations[job.id])
        del active[worker.id]

    for job in jobs:
        env.process(arrive(job))

    while env.peek() != float("inf"):
        instant = env.peek()
        while env.peek() == instant:
            env.step()
        while queue and len(active) < len(workers):
            free = [w for w in workers if w.id not in active]
            used = (
                sum(j.cpu for j in active.values()),
                sum(j.ram for j in active.values()),
            )
            start = perf_counter_ns()
            selected = choose(policy, queue, free, env.now, used, cfg)
            times.append(perf_counter_ns() - start)
            if selected is None:
                break
            job, worker = selected
            queue.remove(job)
            active[worker.id] = job
            env.process(perform(job, worker))
            finish = env.now + durations[job.id]
            schedule.append(
                dict(
                    id=job.id,
                    worker=worker.id,
                    start=env.now,
                    end=finish,
                    wait=env.now - job.arrival,
                    late=finish - job.arrival > job.sla,
                )
            )

    if queue or not schedule:
        raise ValueError("Очередь пуста или содержит невыполнимые заявки")
    priorities = {j.id: j.priority for j in jobs}
    waits = sorted(row["wait"] for row in schedule)
    finish = max(row["end"] for row in schedule)
    span = finish - min(j.arrival for j in jobs)
    metrics = dict(
        weighted=sum(row["wait"] * priorities[row["id"]] for row in schedule)
        / sum(priorities.values()),
        avg=mean(waits),
        median=median(waits),
        p95=waits[ceil(0.95 * len(jobs)) - 1],
        maximum=max(waits),
        turnaround=mean(waits) + mean(durations.values()),
        violations=sum(row["late"] for row in schedule),
        throughput=len(jobs) * 60 / span,
        utilization=100 * sum(durations.values()) / (len(workers) * span),
        finish=finish,
        decision_us=mean(times) / 1000,
        decision_p95_us=sorted(times)[ceil(0.95 * len(times)) - 1] / 1000,
    )
    return dict(name=policy.value, schedule=schedule, metrics=metrics)


def compare(
    jobs: list[Job],
    cfg: Config,
    worker_count: int = 2,
    seed: int = 42,
    variation: int = 0,
) -> list[dict]:
    if len({j.id for j in jobs}) != len(jobs):
        raise ValueError("Идентификаторы должны быть уникальны")
    if any(j.ram > cfg.ram or j.cpu > cfg.cpu for j in jobs):
        raise ValueError("Заявка превышает лимит общего пула")
    workers = [Worker(i + 1) for i in range(worker_count)]
    rng = Random(seed)
    # Факт разыгрывается один раз на все политики и скрыт от choose.
    durations = {
        j.id: max(1, round(j.estimate * (1 + rng.uniform(-variation, variation) / 100)))
        for j in sorted(jobs, key=lambda j: j.id)
    }
    return [simulate(jobs, durations, cfg, workers, policy) for policy in Policy]
