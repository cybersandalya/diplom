import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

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
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("INFRAFLOW_HOME", str(tmp_path))
    monkeypatch.delenv("INFRAFLOW_DATABASE_URL", raising=False)
    monkeypatch.delenv("INFRAFLOW_LOCAL_GIT", raising=False)
    # Отдельная временная БД создаётся только для явного интеграционного теста.
    if url := os.getenv("INFRAFLOW_TEST_URL"):
        if not url.endswith("/infraflow_test"):
            raise ValueError("Нужна отдельная БД infraflow_test")
        monkeypatch.setenv("INFRAFLOW_DATABASE_URL", url)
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
    client.post("/api/auth/logout")
    assert client.get("/api/orders").status_code == 401
    register(client)
    assert client.get("/api/orders").json() == []
    assert action(client, rid, "cancel").status_code == 404
    assert client.post("/api/auth/login", json=account).status_code == 200
    assert action(client, rid, "cancel").status_code == 200
    assert action(client, rid, "cancel").status_code == 409


def create_reviewer():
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
                role="approver",
            )
        )
    return reviewer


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


@pytest.mark.skipif(
    os.getenv("INFRAFLOW_TEST_GIT") != "1", reason="Требуется явный запуск теста Git"
)
def test_local_git(client, tmp_path):
    register(client)
    app.state.local_git = True
    rid = create(
        client, {**order, "service": "Git", "environment": "DEV", "option": "main"}
    ).json()["id"]
    assert action(client, rid, "execute").json()["status"] == "COMPLETED"
    path = next((tmp_path / "repositories").glob(f"request-{rid}-*.git"))
    assert (path / "HEAD").read_text().strip() == "ref: refs/heads/main"
    assert action(client, rid, "execute").status_code == 409
    assert len(list(path.parent.iterdir())) == 1
