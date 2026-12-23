import csv
import os
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.database import database, dispatcher_lock
from backend.app.dispatch import runtime
from backend.app.dispatch.processes import Executor, Scheduler
from backend.app.main import app
from backend.app.portal import hasher

headers = {"X-InfraFlow": "portal"}
order = {
    "service": "VM",
    "name": "demo-db",
    "project": "CRM",
    "environment": "PROD",
    "option": "Ubuntu 24.04",
    "reason": "Репетиция защиты",
}


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("INFRAFLOW_HOME", str(tmp_path))
    monkeypatch.delenv("INFRAFLOW_DATABASE_URL", raising=False)
    monkeypatch.delenv("INFRAFLOW_DB_SECRETS", raising=False)
    monkeypatch.delenv("INFRAFLOW_GIT_BIND", raising=False)
    monkeypatch.delenv("INFRAFLOW_LOCAL_GIT", raising=False)
    for name in (
        "INFRAFLOW_WORKERS",
        "INFRAFLOW_MOCK_TIMEOUT",
        "INFRAFLOW_MOCK_FAIL",
        "INFRAFLOW_REDIS",
    ):
        monkeypatch.delenv(name, raising=False)
    # Отдельная временная БД создаётся только для явного интеграционного теста.
    if url := os.getenv("INFRAFLOW_TEST_URL"):
        if not url.endswith("/infraflow_test"):
            raise ValueError("Нужна отдельная БД infraflow_test")
        monkeypatch.setenv("INFRAFLOW_DATABASE_URL", url)


@pytest.fixture
def client(isolated_db):
    with TestClient(app, headers=headers) as client:
        yield client


def register(client):
    data = {
        "email": uuid4().hex + "@example.org",
        "password": secrets.token_urlsafe(16),
    }
    reply = client.post("/api/auth/register", json=data)
    assert reply.status_code == 200, reply.text
    assert "password" not in reply.text
    return data


def create(client, body=order, key=None):
    return client.post(
        "/api/orders", json=body, headers={"Idempotency-Key": key or str(uuid4())}
    )


def action(client, rid, name, note=""):
    return client.post(f"/api/orders/{rid}/{name}", json={"note": note})


def dispatch(client, ids, policy="FIFO", ram=12):
    return client.post("/api/dispatch", json={"ids": ids, "policy": policy, "ram": ram})


def await_batch(client):
    deadline = monotonic() + 5
    while client.get("/api/portal").json()["dispatch"]:
        assert monotonic() < deadline, "Диспетчер не завершил очередь"
        sleep(0.02)
    return sorted(client.get("/api/orders").json(), key=lambda row: row["id"])


@pytest.mark.parametrize(
    ("policy", "first"),
    [("FIFO", 0), ("SJF", 1), ("Priority", 1), ("Weighted", 1), ("Combined", 1)],
)
def test_dispatch_policies(client, monkeypatch, policy, first):
    monkeypatch.setattr(runtime, "SPEED", 500)
    register(client)
    vm = create(client, {**order, "environment": "DEV"}).json()["id"]
    git = create(
        client, {**order, "environment": "BUILD", "service": "Git", "option": "main"}
    ).json()["id"]
    response = dispatch(client, [git, vm], policy)
    assert response.status_code == 202
    rows = await_batch(client)
    assert rows[first]["assignment"]["position"] == 1
    for row in rows:
        assert row["status"] == "COMPLETED"
        assert row["assignment"]["batch"] == response.json()["batch"]
        assert row["assignment"]["policy"] == policy
        assert [e["status"] for e in row["history"]] == [
            "CREATED",
            "QUEUED",
            "RUNNING",
            "COMPLETED",
        ]
    assert dispatch(client, [vm]).status_code == 409


@pytest.mark.parametrize(("ram", "count"), [(6, 1), (12, 2)])
def test_pool_and_cancel(client, monkeypatch, ram, count):
    monkeypatch.setattr(runtime, "SPEED", 500)
    register(client)
    ids = [
        create(client, {**order, "environment": "TEST"}).json()["id"] for _ in range(3)
    ]
    dispatcher = app.state.dispatcher
    ready = Event()
    release = Event()
    execute = dispatcher.execute

    def blocked(job, user):
        if job.id == ids[count - 1]:
            ready.set()
        assert release.wait(5)
        execute(job, user)

    monkeypatch.setattr(dispatcher, "execute", blocked)
    try:
        assert dispatch(client, ids, ram=ram).status_code == 202
        assert ready.wait(3)
        assert dispatch(client, ids, ram=ram).status_code == 409
        assert action(client, ids[-1], "execute").status_code == 409
        assert action(client, ids[-1], "cancel").status_code == 200
        running = [
            r for r in client.get("/api/orders").json() if r["status"] == "RUNNING"
        ]
        assert {r["assignment"]["slot"] for r in running} == set(range(1, count + 1))
        assert sum(r["profile"]["ram"] for r in running) == ram
        with app.state.engine.connect() as conn:
            holds = conn.execute(select(app.state.tables["reservations"])).all()
            assert {h.request_id for h in holds} == set(ids[:count])
            assert sum(h.ram for h in holds) == ram and sum(h.cpu for h in holds) <= 8
    finally:
        release.set()
    rows = await_batch(client)
    assert [r["status"] for r in rows] == ["COMPLETED", "COMPLETED", "CANCELLED"]
    if ram == 6:
        assert rows[0]["history"][-1]["at"] <= rows[1]["history"][-2]["at"]
    assert "assignment" not in rows[-1]


@pytest.mark.parametrize("cancel", [True, False])
def test_restart_before_first_assignment(isolated_db, monkeypatch, cancel):
    with TestClient(app, headers=headers) as client:
        register(client)
        token = client.cookies["infraflow"]
        rid = create(client, {**order, "environment": "TEST"}).json()["id"]
        # Успели подтвердить запуск, но контроллер ещё не приступил к выбору.
        monkeypatch.setattr(
            app.state.dispatcher.controller, "submit", lambda *args: None
        )
        batch = dispatch(client, [rid]).json()["batch"]
        if cancel:
            assert action(client, rid, "cancel").status_code == 200
    monkeypatch.setattr(runtime, "SPEED", 1000)
    with TestClient(app, headers=headers) as client:
        client.cookies.set("infraflow", token)
        (row,) = await_batch(client)
        if cancel:
            assert row["status"] == "CANCELLED"
            assert "assignment" not in row
        else:
            assert row["status"] == "COMPLETED"
            assert row["assignment"]["batch"] == batch
            assert row["assignment"]["position"] == 1
        assert app.state.dispatcher.active is None
        with app.state.engine.connect() as conn:
            assert (
                conn.scalar(select(app.state.tables["dispatch_state"].c.batch)) is None
            )


def test_second_dispatcher_blocked(client):
    engine = database()
    try:
        with pytest.raises(RuntimeError, match="уже запущен диспетчер"):
            with dispatcher_lock(engine):
                pytest.fail("Второй API получил доступ к восстановлению")
    finally:
        engine.dispose()


def crash_during_dispatch():
    """Только для дочернего процесса. Прерываем API без вызова lifespan shutdown."""
    with TestClient(app, headers=headers) as client:
        client.cookies.set("infraflow", sys.stdin.readline().strip())
        ids = [int(value) for value in sys.stdin.readline().split()]
        runtime.SPEED = 1000
        dispatcher = app.state.dispatcher
        execute = dispatcher.execute
        ready = Event()

        def block_second(job, user):
            if job.id == ids[1]:
                ready.set()
                assert Event().wait(10), "Процесс должен завершиться аварийно"
            execute(job, user)

        dispatcher.execute = block_second
        reply = dispatch(client, ids, policy="SJF", ram=6)
        assert reply.status_code == 202
        assert ready.wait(5)
        assert action(client, ids[-1], "cancel").status_code == 200
        print(reply.json()["batch"], flush=True)
        os._exit(23)


def test_crash_recovery(isolated_db, monkeypatch):
    with TestClient(app, headers=headers) as client:
        register(client)
        token = client.cookies["infraflow"]
        ids = [
            create(client, {**order, "environment": "TEST"}).json()["id"]
            for _ in range(11)
        ]
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            "import runpy, sys; runpy.run_path(sys.argv[1])['crash_during_dispatch']()",
            __file__,
        ],
        input=token + "\n" + " ".join(map(str, ids[:10])) + "\n",
        text=True,
        stdout=subprocess.PIPE,
        timeout=30,
    )
    assert child.returncode == 23
    batch = child.stdout.strip().splitlines()[-1]
    monkeypatch.setattr(runtime, "SPEED", 1000)
    with TestClient(app, headers=headers) as client:
        client.cookies.set("infraflow", token)
        rows = await_batch(client)
        assert [r["status"] for r in rows] == [
            "COMPLETED",
            "FAILED",
            *(["COMPLETED"] * 7),
            "CANCELLED",
            "QUEUED",
        ]
        for position, row in enumerate(rows[:9], 1):
            assignment = row["assignment"]
            assert assignment["batch"] == batch
            assert assignment["position"] == position
            assert assignment["policy"] == "SJF"
            assert assignment["ram_limit"] == 6
            assert [e["status"] for e in row["history"]] == [
                "CREATED",
                "QUEUED",
                "RUNNING",
                row["status"],
            ]
        assert all("assignment" not in row for row in rows[9:])
    with TestClient(app, headers=headers) as client:
        client.cookies.set("infraflow", token)
        assert await_batch(client) == rows
        assert dispatch(client, [ids[-1]]).status_code == 202
        assert await_batch(client)[-1]["status"] == "COMPLETED"


@pytest.mark.parametrize("reason", ["TIMEOUT", "SIMULATED_FAILURE"])
def test_mock_failure(client, monkeypatch, reason):
    register(client)
    monkeypatch.setattr(runtime, "SPEED", 1000)
    if reason == "TIMEOUT":
        monkeypatch.setenv("INFRAFLOW_MOCK_TIMEOUT", "0.001")
    else:
        monkeypatch.setenv("INFRAFLOW_MOCK_FAIL", "VM")
    rid = create(client, {**order, "environment": "TEST"}).json()["id"]
    assert dispatch(client, [rid]).status_code == 202
    (row,) = await_batch(client)
    assert row["status"] == "FAILED" and row["result"]["code"] == reason
    with app.state.engine.connect() as conn:
        assert not conn.execute(select(app.state.tables["reservations"])).all()


def test_process_queue(client, monkeypatch):
    register(client)
    d = app.state.dispatcher
    monkeypatch.setattr(d, "distributed", True)
    ids = [
        create(client, {**order, "environment": "TEST"}).json()["id"] for _ in range(4)
    ]
    assert dispatch(client, ids, ram=6).status_code == 202
    s = Scheduler(d)
    one, two = Executor(d, 1), Executor(d, 2)
    assert one.beat() and two.beat()
    assert not Executor(d, 1).beat()
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(lambda _: Scheduler(d).tick(), range(2))).count(1) == 1
    assert action(client, ids[0], "cancel").status_code == 200
    assert one.take() is None
    assert s.tick() == 1
    # Просрочка до принятия. Вторая попытка допускается без события RUNNING.
    w = app.state.tables["workers"]

    def expire():
        with app.state.engine.begin() as conn:
            conn.execute(w.update().where(w.c.slot == 1).values(heartbeat=0))

    expire()
    assert s.tick() == 2
    assert not one.take()
    job = two.take()
    assert job.id == ids[1] and not two.take()
    assert action(client, job.id, "cancel").status_code == 409
    assert two.finish(job, "COMPLETED", {"message": "ok"})
    assert one.beat()
    assert s.tick() == 1
    lost = one.take()
    expire()
    assert one.beat()
    assert not one.finish(lost, "COMPLETED", {"message": "late"})
    expire()
    assert s.tick() == 2
    assert not one.finish(lost, "COMPLETED", {"message": "late"})
    assert two.finish(two.take(), "COMPLETED", {"message": "ok"})
    assert not s.tick()
    rows = await_batch(client)
    assert [r["status"] for r in rows] == [
        "CANCELLED",
        "COMPLETED",
        "FAILED",
        "COMPLETED",
    ]
    assert rows[2]["result"]["code"] == "WORKER_LOST"
    assert [r["assignment"]["position"] for r in rows[1:]] == [1, 2, 3]
    assert all(
        sum(e["status"] == "RUNNING" for e in r["history"]) == 1 for r in rows[1:]
    )


def test_dispatch_permissions(client):
    assert dispatch(client, [1]).status_code == 401
    register(client)
    vm = create(client, {**order, "environment": "TEST"}).json()["id"]
    pending = create(client).json()["id"]
    app.state.local_git = True
    git = create(
        client, {**order, "environment": "DEV", "service": "Git", "option": "main"}
    ).json()["id"]
    for ids in ([vm, vm], [vm, pending], [git]):
        assert dispatch(client, ids).status_code == 409
    assert dispatch(client, [vm], ram=1).status_code == 422
    assert dispatch(client, [vm], policy="other").status_code == 422
    register(client)
    assert dispatch(client, [vm]).status_code == 409


def test_demo_queue(client):
    register(client)
    for service, option, env in [
        ("VM", "Ubuntu 24.04", "DEV"),
        ("Linux", "Python 3.12", "TEST"),
        ("Git", "main", "BUILD"),
    ]:
        body = {**order, "service": service, "option": option, "environment": env}
        assert create(client, body).status_code == 200
    before = client.get("/api/orders").json()
    jobs = []
    for row in reversed(before):
        assert row["status"] == "QUEUED"
        spec = row["profile"]
        keys = ("estimate", "cpu", "ram", "priority", "sla")
        jobs.append(
            {
                "id": row["id"],
                "arrival": 0,
                "service": spec["code"],
                **{k: spec[k] for k in keys},
            }
        )
    assert [job["priority"] for job in jobs] == [1, 2, 3]
    runs = client.post("/api/compare", json={"jobs": jobs}).json()
    assert len(runs) == 5
    metrics = {run["name"]: run["metrics"] for run in runs}
    assert (metrics["FIFO"]["avg"], metrics["FIFO"]["finish"]) == (20, 90)
    assert (metrics["SJF"]["avg"], metrics["SJF"]["finish"]) == (5, 105)
    assert client.get("/api/orders").json() == before


def test_account_and_permissions(client):
    assert client.get("/api/orders").status_code == 401
    assert (
        client.post(
            "/api/auth/logout", headers={"Origin": "http://foreign"}
        ).status_code
        == 403
    )
    account = register(client)
    key = str(uuid4())
    rid = create(client, key=key).json()["id"]
    assert create(client, key=key).json()["id"] == rid
    assert create(client, {**order, "name": "other"}, key).status_code == 409
    assert create(client, {**order, "option": "other"}).status_code == 422
    assert create(client, {**order, "name": "../../escape"}).status_code == 422
    assert create(client, {**order, "priority": 5}).status_code == 422
    assert action(client, rid, "execute").status_code == 409
    assert action(client, rid, "approve").status_code == 403
    assert client.post("/api/auth/logout", json={}).status_code == 200
    assert client.get("/api/portal").json()["account"] is None
    assert client.get("/api/orders").status_code == 401
    register(client)
    assert client.get("/api/orders").json() == []
    assert action(client, rid, "cancel").status_code == 404
    assert client.post("/api/auth/login", json=account).status_code == 200
    assert action(client, rid, "cancel").status_code == 200
    assert action(client, rid, "cancel").status_code == 409


def create_reviewer(role="approver"):
    reviewer = {
        "email": uuid4().hex + "@example.org",
        "password": secrets.token_urlsafe(16),
    }
    users = app.state.tables["users"]
    with app.state.engine.begin() as conn:
        conn.execute(
            users.insert().values(
                email=reviewer["email"],
                password_hash=hasher.hash(reviewer["password"]),
                role=role,
            )
        )
    return reviewer


def test_monitor_and_csv(client, monkeypatch):
    assert client.get("/api/ready").json() == {"ready": True}
    monitor = "/api/admin/monitor"
    export = "/api/admin/assignments.csv"
    assert client.get(monitor).status_code == 401
    register(client)
    assert client.get(monitor).status_code == client.get(export).status_code == 403
    monkeypatch.setattr(runtime, "SPEED", 1000)
    rid = create(client, {**order, "environment": "DEV"}).json()["id"]
    batch = dispatch(client, [rid]).json()["batch"]
    await_batch(client)
    assert (
        client.post("/api/auth/login", json=create_reviewer("admin")).status_code == 200
    )
    view = client.get(monitor).json()
    assert view["counts"]["COMPLETED"] >= 1 and len(view["slots"]) == 2
    assert view["ram"] == view["cpu"] == 0
    data = list(csv.DictReader(client.get(export).text.splitlines()))
    (row,) = [r for r in data if r["batch"] == batch]
    assert row["request_id"] == str(rid) and row["status"] == "COMPLETED"
    assert row["ram_gib"] == "6" and "email" not in row


def test_cloud_preview(client):
    account = register(client)
    body = {**order, "deployment_target": "cloud", "hours": 24}
    for hours in [None, True, 0, 745, 1.2]:
        assert create(client, {**body, "hours": hours}).status_code == 422
    assert (
        create(client, {**body, "service": "Git", "option": "main"}).status_code == 422
    )
    assert create(client, {**body, "hourly_kopecks": 0}).status_code == 422
    assert create(client, {**body, "command": "apply"}).status_code == 422
    key = str(uuid4())
    rid = create(client, body, key).json()["id"]
    assert create(client, body, key).json()["id"] == rid
    assert create(client, {**body, "hours": 11}, key).status_code == 409
    assert action(client, rid, "execute").status_code == 409
    reviewer = create_reviewer()
    assert client.post("/api/auth/login", json=reviewer).status_code == 200
    assert action(client, rid, "approve").status_code == 200
    assert client.post("/api/auth/login", json=account).status_code == 200
    assert dispatch(client, [rid]).status_code == 409
    assert action(client, rid, "execute").json()["status"] == "COMPLETED"
    (row,) = client.get("/api/orders").json()
    assert (
        row["mode"] == "cloud_preview"
        and row["profile"]["quote"]["total_kopecks"] == 10800
    )
    assert row["result"]["tfvars"] == dict(
        vm_name=body["name"],
        os_image="Ubuntu 24.04",
        vcpu=2,
        ram_gib=4,
        disk_gib=20,
        hours=24,
        hourly_kopecks=450,
    )
    assert action(client, rid, "execute").status_code == 409
    assert client.post("/api/auth/login", json=reviewer).status_code == 200
    assert "tfvars" not in client.get("/api/orders").json()[0]["result"]


def test_reviewer(client):
    owner = register(client)
    rid = create(client).json()["id"]
    second = create(client).json()["id"]
    reviewer = create_reviewer()
    assert client.post("/api/auth/login", json=reviewer).status_code == 200
    users = app.state.tables["users"]
    with app.state.engine.begin() as conn:
        assert conn.scalar(
            select(users.c.password_hash).where(users.c.email == owner["email"])
        ).startswith("$argon2id$")
    assert action(client, create(client).json()["id"], "approve").status_code == 403
    assert action(client, rid, "approve").status_code == 200
    assert action(client, second, "reject").status_code == 422
    assert action(client, second, "reject", "Нет квоты").status_code == 200
    assert action(client, rid, "execute").status_code == 403
    client.post("/api/auth/login", json=owner)
    assert action(client, rid, "execute").json()["status"] == "COMPLETED"
    assert action(client, rid, "execute").status_code == 409
    rejected, done = client.get("/api/orders").json()
    assert rejected["status"] == "REJECTED"
    assert done["mode"] == "mock"
    assert [e["status"] for e in done["history"]] == [
        "CREATED",
        "PENDING_APPROVAL",
        "QUEUED",
        "RUNNING",
        "COMPLETED",
    ]


def test_competing_transitions(client):
    register(client)
    rid = create(client, {**order, "environment": "DEV"}).json()["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda name: action(client, rid, name).status_code,
                ["cancel", "execute"],
            )
        )
    assert sorted(results) == [200, 409]


def test_approval_and_cancellation(client):
    register(client)
    rid = create(client).json()["id"]
    # Вторая сессия использует тот же сервер и отдельную cookie.
    reviewer = TestClient(app, headers=headers)
    try:
        assert (
            reviewer.post("/api/auth/login", json=create_reviewer()).status_code == 200
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            approve = pool.submit(action, reviewer, rid, "approve")
            cancel = pool.submit(action, client, rid, "cancel")
        for reply in [approve.result(), cancel.result()]:
            assert reply.status_code in (200, 409)
        row = client.get("/api/orders").json()[0]
        # Отмена возможна и сразу после успешного согласования.
        expected = ["CREATED", "PENDING_APPROVAL"]
        if approve.result().is_success:
            expected.append("QUEUED")
        if cancel.result().is_success:
            expected.append("CANCELLED")
        assert len(expected) > 2
        assert row["status"] == expected[-1]
        assert [e["status"] for e in row["history"]] == expected
    finally:
        reviewer.close()


def test_container_role_uses_mounted_secret(tmp_path, monkeypatch):
    monkeypatch.delenv("INFRAFLOW_DATABASE_URL", raising=False)
    monkeypatch.setenv("INFRAFLOW_DB_SECRETS", str(tmp_path))
    (tmp_path / "platform_app").write_text(secrets.token_hex(16), encoding="ascii")
    engine = database()
    assert engine.url.username == "platform_app"
    assert engine.url.host == "postgres"
    assert engine.url.database == "it_services"
    with pytest.raises(FileNotFoundError):
        database(owner=True)
    engine.dispose()


@pytest.mark.skipif(
    os.getenv("INFRAFLOW_TEST_GIT") != "1", reason="Требуется явный запуск теста Git"
)
@pytest.mark.parametrize("bind", [False, True])
def test_local_git(client, tmp_path, monkeypatch, bind):
    if bind:
        monkeypatch.setenv("INFRAFLOW_GIT_BIND", "1")
    register(client)
    app.state.local_git = True
    rid = create(
        client, {**order, "service": "Git", "environment": "DEV", "option": "main"}
    ).json()["id"]
    assert action(client, rid, "execute").json()["status"] == "COMPLETED"
    path = next((tmp_path / "repositories").glob(f"request-{rid}-*.git"))
    address = client.get("/api/orders").json()[0]["result"]["path"]
    assert address == (
        f"./.infraflow/repositories/{path.name}" if bind else path.as_uri()
    )
    assert (path / "HEAD").read_text().strip() == "ref: refs/heads/main"
    assert action(client, rid, "execute").status_code == 409
    assert len(list(path.parent.iterdir())) == 1
