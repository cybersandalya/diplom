"""Автономные синтетические серии. Запуск через python -m scheduling.experiment."""

import argparse
import csv
import json
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import mean

from .policies import Config, Job, Policy, Worker
from .simulation import simulate


# Независимый снимок демонстрационного каталога. Не является измерением.
PROFILES = (
    ("VM", 90, 4, 6, 180),
    ("PostgreSQL", 30, 2, 3, 90),
    ("Docker", 45, 3, 4, 100),
    ("Git", 15, 1, 1, 75),
    ("Linux", 60, 2, 2, 120),
)


def generate(size, seed, rho, peak=False):
    rng = Random(seed)
    rate = rho * 2 / mean(p[1] for p in PROFILES)
    # Обратное преобразование интегральной интенсивности. При пике
    # ожидаемое число приходов за период T равно 1.4 * rate * T.
    period = size / rate / (1.4 if peak else 1)
    clock = 0.0
    jobs = []
    for i in range(1, size + 1):
        clock += rng.expovariate(rate)
        instant = clock
        if peak:
            instant -= min(max(0, clock - 0.4 * period), 0.6 * period) * 2 / 3
        name, estimate, cpu, ram, sla = rng.choice(PROFILES)
        jobs.append(
            Job(i, name, int(instant), rng.randint(1, 5), estimate, cpu, ram, sla)
        )
    return jobs


def check(rows, jobs, durations, cfg):
    """Проверка по независимому проходу в порядке начала операций."""
    left = {j.id: j for j in jobs}
    running = {}
    previous = -1
    for r in rows:
        job = left.pop(r["id"])
        start = r["start"]
        slot = r["worker"]
        running = {w: v for w, v in running.items() if v[0] > start}
        if (
            start < previous
            or start < job.arrival
            or slot not in (1, 2)
            or slot in running
            or r["end"] - start != durations[job.id]
            or r["wait"] != start - job.arrival
        ):
            raise ValueError("Нарушена последовательность операций")
        running[slot] = (r["end"], job)
        if (
            sum(v.cpu for _, v in running.values()) > cfg.cpu
            or sum(v.ram for _, v in running.values()) > cfg.ram
        ):
            raise ValueError("Превышен лимит пула")
        previous = start
    if left:
        raise ValueError("Потеряны заявки")


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def run(directory, size, seed, rho, peak=False, variation=20, repeat=False):
    cfg = Config()
    jobs = generate(size, seed, rho, peak)
    rng = Random(seed + 1000000)
    durations = {
        j.id: max(1, round(j.estimate * (1 + rng.uniform(-variation, variation) / 100)))
        for j in jobs
    }
    directory.mkdir(parents=True, exist_ok=False)
    flow = directory / "flow.csv"
    write_csv(flow, [{**asdict(j), "duration": durations[j.id]} for j in jobs])
    digest = sha256(flow.read_bytes()).hexdigest()
    config = dict(
        mode="synthetic",
        size=size,
        seed=seed,
        rho=rho,
        peak=peak,
        variation=variation,
        workers=2,
        pool=asdict(cfg),
        flow_sha256=digest,
    )
    (directory / "config.json").write_text(
        json.dumps(config, indent=2), encoding="utf-8"
    )
    metrics = []
    for policy in Policy:
        args = jobs, durations, cfg, [Worker(1), Worker(2)], policy
        result = simulate(*args)
        rows = result["schedule"]
        check(rows, jobs, durations, cfg)
        if repeat and rows != simulate(*args)["schedule"]:
            raise ValueError("Повторное расписание отличается")
        write_csv(directory / (policy.value + ".csv"), rows)
        metrics.append(
            dict(
                mode="synthetic",
                seed=seed,
                policy=policy.value,
                flow_sha256=digest,
                **result["metrics"],
            )
        )
    write_csv(directory / "metrics.csv", metrics)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--size", type=int, choices=[100, 1000, 10000], default=100)
    parser.add_argument("--rho", type=float, choices=[0.5, 0.85, 1.1], default=0.85)
    parser.add_argument("--peak", action="store_true")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--variation", type=int, choices=range(91), default=20, metavar="0..90"
    )
    parser.add_argument("--repeat", action="store_true")
    data = run(**vars(parser.parse_args()))
    print("Синтетический поток", data[0]["flow_sha256"], "проверено политик", len(data))


if __name__ == "__main__":
    main()
