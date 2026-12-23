import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_documentation_links():
    documents = [ROOT / "README.md", *ROOT.glob("docs/*.md")]
    for doc in documents:
        for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
            if "://" not in link:
                assert (doc.parent / link.split("#")[0]).exists(), (doc, link)


def test_separate_scheduler_and_backend():
    for path in ("backend/app/dispatch", "scheduling/src/scheduling", "frontend/src"):
        assert (ROOT / path).is_dir()


def test_local_defaults():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    values = dict(
        line.split("=", 1) for line in lines if line and not line.startswith("#")
    )
    assert values["AUTOMATION_MODE"] == "mock"
    assert values["POSTGRES_PASSWORD"] == ""
    assert int(values["WORKER_COUNT"]) >= 2


def test_compose_dependencies():
    config = yaml.safe_load((ROOT / "compose.infra.yaml").read_text(encoding="utf-8"))
    services = config["services"]
    for name in ("redis", "postgres"):
        assert services[name]["healthcheck"]["test"]
        assert all(port.startswith("127.0.0.1:") for port in services[name]["ports"])
    password = services["postgres"]["environment"]["POSTGRES_PASSWORD"]
    assert password.startswith("${POSTGRES_PASSWORD:?")


def test_docker_portal_defaults():
    services = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))[
        "services"
    ]
    db, migrate, web = (services[name] for name in ("postgres", "migrate", "web"))
    assert not db.get("ports")
    assert web["ports"] == ["127.0.0.1:${INFRAFLOW_PORT:-8001}:8001"]
    assert web["environment"]["INFRAFLOW_LOCAL_GIT"] == "${INFRAFLOW_LOCAL_GIT:-0}"
    assert "owner:/run/owner:ro" in migrate["volumes"]
    assert "app_key:/run/app:ro" in web["volumes"]
    assert all("owner:" not in v and "docker.sock" not in v for v in web["volumes"])
    assert migrate["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert web["depends_on"]["migrate"]["condition"] == "service_completed_successfully"
    assert web["image"] == migrate["image"]


def test_isolated_mock_services():
    workers = yaml.safe_load(
        (ROOT / "compose.workers.yaml").read_text(encoding="utf-8")
    )["services"]
    monitor = yaml.safe_load(
        (ROOT / "compose.monitor.yaml").read_text(encoding="utf-8")
    )["services"]
    assert workers["web"]["environment"]["INFRAFLOW_WORKERS"] == "1"
    for service in (
        workers["scheduler"],
        workers["worker1"],
        workers["worker2"],
        monitor["metrics"],
    ):
        assert service["volumes"] == ["app_key:/run/app:ro"]
        assert not service.get("ports")
        assert "redis" not in service["depends_on"]
    assert not workers["redis"].get("ports") and not monitor["prometheus"].get("ports")
    assert monitor["grafana"]["ports"][0].startswith("127.0.0.1:")
    assert {workers[n]["command"][-1] for n in ("worker1", "worker2")} == {"1", "2"}
