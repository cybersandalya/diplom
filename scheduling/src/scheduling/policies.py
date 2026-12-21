from dataclasses import dataclass
from enum import StrEnum


class Policy(StrEnum):
    FIFO = "FIFO"
    SJF = "SJF"
    PRIORITY = "Priority"
    WEIGHTED = "Weighted"
    COMBINED = "Combined"


@dataclass(frozen=True)
class Job:
    id: int
    service: str
    arrival: int
    priority: int
    estimate: int
    cpu: int
    ram: int
    sla: int


@dataclass(frozen=True)
class Worker:
    id: int
    services: frozenset[str] | None = None


@dataclass(frozen=True)
class Config:
    cpu: int = 8
    ram: int = 12
    alpha: float = 1
    beta: float = 1
    gamma: float = 1
    delta: float = 1
    max_wait: int = 90
    reference: int = 120


def score(policy: Policy, job: Job, now: int, used: tuple[int, int], cfg: Config):
    if policy == Policy.FIFO:
        return -job.arrival
    if policy == Policy.SJF:
        return -job.estimate
    if policy == Policy.PRIORITY:
        return job.priority

    priority = (job.priority - 1) / 4
    duration = min(job.estimate / cfg.reference, 1)
    base = cfg.alpha * priority - cfg.gamma * duration
    if policy == Policy.WEIGHTED:
        return base
    if policy != Policy.COMBINED:
        raise ValueError("Неизвестный алгоритм")

    waiting = min((now - job.arrival) / cfg.max_wait, 1)
    pressure = max(
        ((load + demand) ** 2 - load**2) / limit**2
        for load, demand, limit in (
            (used[0], job.cpu, cfg.cpu),
            (used[1], job.ram, cfg.ram),
        )
    )
    return base + cfg.beta * waiting - cfg.delta * pressure


def choose(
    policy: Policy,
    queue: list[Job],
    free: list[Worker],
    now: int,
    used: tuple[int, int],
    cfg: Config,
) -> tuple[Job, Worker] | None:
    """Выбираем одну допустимую пару. Все работники используют общий пул."""
    best = None
    result = None
    for job in queue:
        if (
            job.arrival > now
            or job.cpu + used[0] > cfg.cpu
            or job.ram + used[1] > cfg.ram
        ):
            continue
        compatible = (
            w for w in free if w.services is None or job.service in w.services
        )
        worker = min(compatible, key=lambda w: w.id, default=None)
        if worker is None:
            continue
        urgent = policy == Policy.COMBINED and now - job.arrival >= cfg.max_wait
        value = 0 if urgent else score(policy, job, now, used, cfg)
        rank = (urgent, value, -job.arrival, -job.id, -worker.id)
        if best is None or rank > best:
            best, result = rank, (job, worker)
    return result
