"""Подготовка проекта из чистого клона и запуск локального портала."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path


def run(*args):
    print(">", *args, flush=True)
    subprocess.run(args, check=True)


def cached_step(marker, sources, command):
    """Запоминаем входы только после успешного выполнения команды."""
    digest = hashlib.sha256()
    for path in sorted(sources):
        digest.update(path.as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    fingerprint = digest.hexdigest()
    if marker.is_file() and marker.read_text(encoding="ascii") == fingerprint:
        return
    marker.unlink(missing_ok=True)
    run(*command)
    marker.write_text(fingerprint, encoding="ascii")


def build():
    npm = shutil.which("npm.cmd")
    if not npm or not shutil.which("node"):
        raise SystemExit("Установите Node.js 24 с npm и откройте терминал заново.")

    frontend = Path("frontend")
    cached_step(
        Path(".venv/.infraflow-deps"),
        [
            Path("requirements.txt"),
            Path("requirements-check.txt"),
            Path("scheduling/pyproject.toml"),
        ],
        [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
    )
    npm_cmd = [npm, "--prefix", "frontend"]
    packages = [frontend / "package.json", frontend / "package-lock.json"]
    cached_step(
        frontend / "node_modules/.infraflow-deps",
        packages,
        [*npm_cmd, "ci", "--include=dev", "--no-audit", "--no-fund"],
    )
    # Сборка также проверяет TypeScript и учитывает изменения после git pull.
    inputs = [p for p in (frontend / "src").rglob("*") if p.is_file()]
    inputs.extend(
        frontend / name for name in ("index.html", "tsconfig.json", "vite.config.ts")
    )
    marker = frontend / "dist/.infraflow-build"
    if not (frontend / "dist/index.html").is_file():
        marker.unlink(missing_ok=True)
    cached_step(marker, packages + inputs, [*npm_cmd, "run", "build"])
    print("Сборка InfraFlow готова.", flush=True)


def main():
    parser = argparse.ArgumentParser(prog="python -m backend.start")
    parser.add_argument(
        "--build-only", action="store_true", help="Только собрать проект"
    )
    parser.add_argument(
        "--git", action="store_true", help="Включить локальную услугу Git"
    )
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        raise SystemExit("Для .venv нужен Python 3.12 или новее.")
    build()
    if args.build_only:
        return
    if args.git and not shutil.which("git"):
        raise SystemExit(
            "Установите Git или запустите python -m backend.start без --git."
        )
    if os.getenv("INFRAFLOW_DATABASE_URL"):
        raise SystemExit(
            "Для внешней БД после миграций запустите python -m uvicorn backend.app.main:app --port 8001."
        )
    if (
        not shutil.which("docker")
        or subprocess.run(
            ["docker", "info", "--format", "{{.OSType}}"],
            check=False,
            capture_output=True,
        ).stdout.strip()
        != b"linux"
    ):
        raise SystemExit(
            "Запустите Docker Desktop с Linux-контейнерами. Запуск с SQLite описан в README.md."
        )
    run(sys.executable, "-m", "backend.bootstrap")
    os.environ["INFRAFLOW_LOCAL_GIT"] = "1" if args.git else "0"
    print("Откройте http://127.0.0.1:8001/  ·  Остановка Ctrl+C", flush=True)
    run(
        sys.executable,
        "-m",
        "uvicorn",
        "backend.app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8001",
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Ошибка запуска InfraFlow — {exc}") from None
    except KeyboardInterrupt:
        pass
