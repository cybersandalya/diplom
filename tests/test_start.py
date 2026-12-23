import subprocess
import sys

import pytest

from backend import start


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
    monkeypatch.setattr(sys, "argv", ["start-native.cmd", *flags])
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
