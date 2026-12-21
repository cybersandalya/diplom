from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from scheduling.policies import Job, Config, Policy, Worker, choose
from scheduling.simulation import compare

a = Job(1, "VM", 0, 1, 10, 4, 6, 10)
b = Job(2, "Git", 0, 3, 2, 1, 1, 6)
c = Job(3, "Docker", 0, 5, 9, 3, 5, 12)


def test_hand_calculation():
    fifo, sjf, priority, weighted, combined = compare(
        [a, b, c], Config(reference=10), 1
    )
    assert [
        [s["id"] for s in r["schedule"]]
        for r in (fifo, sjf, priority, weighted, combined)
    ] == [[1, 2, 3], [2, 3, 1], [3, 2, 1], [2, 3, 1], [2, 3, 1]]
    metrics = fifo["metrics"]
    assert metrics["weighted"] == 10
    assert metrics["violations"] == 2
    assert metrics["avg"] == pytest.approx(22 / 3)
    assert metrics["p95"] == 12
    assert metrics["turnaround"] == pytest.approx(43 / 3)


def test_aging_and_compatibility():
    workers = [Worker(1, frozenset({"Docker"})), Worker(2)]
    new = replace(c, arrival=91)
    assert choose(Policy.COMBINED, [a, new], workers, 91, (0, 0), Config()) == (
        a,
        workers[1],
    )
    assert choose(Policy.SJF, [new], workers, 90, (0, 0), Config()) is None


def test_pressure_changes_decision():
    heavy = replace(c, cpu=6, ram=1)
    light = replace(b, priority=4, estimate=9)
    args = ([heavy, light], [Worker(1)], 0, (1, 1))
    assert choose(Policy.COMBINED, *args, Config())[0] == light
    assert choose(Policy.COMBINED, *args, Config(delta=0))[0] == heavy


@pytest.mark.parametrize("workers", [1, 2, 4])
def test_shared_pool_and_reproducibility(workers):
    jobs = [replace([a, b, c][i % 3], id=i + 1, arrival=i // 4) for i in range(100)]
    cfg = Config(cpu=5, ram=7)
    results = compare(jobs, cfg, workers, 22, 50)
    repeat = compare(jobs, cfg, workers, 22, 50)
    durations = {}
    for run, other in zip(results, repeat, strict=True):
        rows = run["schedule"]
        assert rows == other["schedule"]
        assert sorted(r["id"] for r in rows) == list(range(1, 101))
        for row in rows:
            length = row["end"] - row["start"]
            assert length == durations.setdefault(row["id"], length) > 0
            assert row["start"] >= jobs[row["id"] - 1].arrival
            active = [r for r in rows if r["start"] <= row["start"] < r["end"]]
            assert len(active) == len({r["worker"] for r in active}) <= workers
            assert sum(jobs[r["id"] - 1].cpu for r in active) <= cfg.cpu
            assert sum(jobs[r["id"] - 1].ram for r in active) <= cfg.ram


def test_simultaneous_arrivals_and_finishes():
    later = replace(b, arrival=10)
    runs = compare([a, replace(c, arrival=1), later], Config(), 1)
    assert runs[1]["schedule"][1]["id"] == later.id


def test_api():
    client = TestClient(app)
    assert len(client.post("/api/compare", json={"jobs": [vars(a)]}).json()) == 5
    for jobs in (
        [],
        [vars(a)] * 2,
        [vars(replace(a, cpu=20))],
        [vars(replace(a, priority=0))],
    ):
        assert client.post("/api/compare", json={"jobs": jobs}).status_code == 422
