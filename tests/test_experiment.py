import csv
from dataclasses import replace
from hashlib import sha256

import pytest

from scheduling.experiment import check, generate, run
from scheduling.policies import Config


def test_repeated_peak(tmp_path):
    a = generate(100, 3, 0.85)
    b = generate(100, 3, 0.85, True)
    assert a != b
    assert all(
        replace(j, arrival=k.arrival) == k and j.arrival >= k.arrival
        for j, k in zip(a, b, strict=True)
    )
    dest = tmp_path / "series"
    results = run(dest, 100, 3, 0.85, peak=True, repeat=True)
    assert len(results) == 5
    assert {r["flow_sha256"] for r in results} == {
        sha256((dest / "flow.csv").read_bytes()).hexdigest()
    }
    for row in results:
        with (dest / (row["policy"] + ".csv")).open() as f:
            assert len(list(csv.DictReader(f))) == 100
    with pytest.raises(FileExistsError):
        run(dest, 100, 3, 0.85)


def test_refuse_overlapping_slot():
    jobs = [replace(j, arrival=0) for j in generate(2, 7, 0.5)]
    rows = [dict(start=0, end=1, worker=1, id=j.id, wait=0) for j in jobs]
    with pytest.raises(ValueError):
        check(rows, jobs, {1: 1, 2: 1}, Config())
