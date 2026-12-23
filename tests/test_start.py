import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from backend import start

ROOT = Path(__file__).resolve().parents[1]


def test_single_windows_launcher():
    scripts = {p.name for p in ROOT.iterdir() if p.suffix.lower() in {".cmd", ".bat"}}
    assert scripts == {"start.cmd"}


@pytest.fixture
def launcher(tmp_path):
    if sys.platform != "win32":
        pytest.skip("Проверка командного файла Windows")
    # Подмена Docker в копии проекта. Проверяем и запуск из другого каталога.
    project = tmp_path / "stand"
    project.mkdir()
    shutil.copyfile(ROOT / "start.cmd", project / "start.cmd")
    (project / "docker.cmd").write_text(
        """@echo off
if not "%COMPOSE_PATH_SEPARATOR%"==";" exit /b 10
if not "%COMPOSE_FILE%"=="compose.yaml;compose.workers.yaml;compose.monitor.yaml" exit /b 11
if not "%INFRAFLOW_LOCAL_GIT%"=="1" exit /b 12
echo %*>>calls.txt
if "%~3"=="web" if "%~2"=="port" echo 127.0.0.1:8002
if "%~3"=="grafana" if "%~2"=="port" echo 127.0.0.1:3010
if "%~2"=="up" if defined FAIL_UP exit /b 1
exit /b 0
""",
        encoding="ascii",
    )

    def run(*args, fail=False):
        env = dict(
            os.environ,
            CI="1",
            PATH=str(project),
            PATHEXT=".CMD",
            INFRAFLOW_LOCAL_GIT="0",
            FAIL_UP="1" if fail else "",
        )
        result = subprocess.run(
            [os.environ["COMSPEC"], "/d", "/c", r"stand\start.cmd", *args],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            timeout=10,
        )
        log = project / "calls.txt"
        calls = log.read_text(encoding="ascii").splitlines() if log.exists() else []
        return result, calls

    return run


def test_double_click_starts_full_stack(launcher):
    result, calls = launcher()
    assert result.returncode == 0, result.stderr
    assert "compose up --build -d --wait" in calls
    assert b"http://127.0.0.1:8002/" in result.stdout
    assert b"http://127.0.0.1:3010/" in result.stdout


@pytest.mark.parametrize(
    ("flag", "command"),
    [
        ("--check", "compose config --quiet"),
        ("--status", "compose ps -a"),
        ("--stop", "compose down"),
        ("--build-only", "compose build web"),
        ("--reviewer", "compose exec web python -m backend.reviewer"),
        ("--admin", "compose exec web python -m backend.reviewer --admin"),
    ],
)
def test_launcher_action(launcher, flag, command):
    result, calls = launcher(flag)
    assert result.returncode == 0
    assert calls == [command]


def test_launcher_rejects_bad_arguments(launcher):
    result, calls = launcher("--stop", "--unknown")
    assert result.returncode == 2 and not calls


def test_launcher_propagates_start_failure(launcher):
    result, calls = launcher(fail=True)
    assert result.returncode != 0
    assert calls[-1] == "compose up --build -d --wait"


def test_build_refreshes_only_changed_inputs(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(start.shutil, "which", lambda name: name)
    for path in (
        ".venv",
        "scheduling",
        "frontend/src",
        "frontend/node_modules",
        "frontend/dist",
    ):
        (tmp_path / path).mkdir(parents=True)
    for name in (
        "requirements.txt",
        "requirements-check.txt",
        "scheduling/pyproject.toml",
        "frontend/index.html",
        "frontend/tsconfig.json",
        "frontend/vite.config.ts",
        "frontend/package.json",
        "frontend/package-lock.json",
        "frontend/dist/index.html",
    ):
        (tmp_path / name).touch()
    calls = []
    monkeypatch.setattr(start, "run", lambda *args: calls.append(args))
    start.build()
    assert len(calls) == 3
    calls.clear()
    start.build()
    assert calls == []
    (tmp_path / "frontend/src/App.tsx").touch()
    start.build()
    assert [cmd[-1] for cmd in calls] == ["build"]
    calls.clear()
    (tmp_path / "requirements-check.txt").write_text("pytest")
    start.build()
    assert len(calls) == 1 and "pip" in calls[0]


def test_failed_build_can_be_retried(tmp_path):
    marker = tmp_path / "marker"
    with pytest.raises(subprocess.CalledProcessError):
        start.cached_step(marker, [], [sys.executable, "-c", "raise SystemExit(1)"])
    assert not marker.exists()
    start.cached_step(marker, [], [sys.executable, "-c", "pass"])
    assert marker.is_file()


@pytest.mark.parametrize(
    "flags,git", [([], "0"), (["--git"], "1"), (["--build-only"], None)]
)
def test_start_modes(monkeypatch, flags, git):
    monkeypatch.setattr(sys, "argv", ["backend.start", *flags])
    monkeypatch.delenv("INFRAFLOW_DATABASE_URL", raising=False)
    monkeypatch.setenv("INFRAFLOW_LOCAL_GIT", "0")
    calls = []
    monkeypatch.setattr(start, "build", lambda: calls.append("build"))
    monkeypatch.setattr(start, "run", lambda *args: calls.append(args[2]))
    monkeypatch.setattr(start.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        start.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a, 0, stdout=b"linux"),
    )
    start.main()
    if git is None:
        assert calls == ["build"]
    else:
        assert calls == ["build", "backend.bootstrap", "uvicorn"]
        assert start.os.environ["INFRAFLOW_LOCAL_GIT"] == git
