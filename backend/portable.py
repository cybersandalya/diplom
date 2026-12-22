"""Автономная демонстрация с отдельной базой SQLite."""

import argparse
import os
import shutil
from pathlib import Path

import uvicorn

from backend.app.main import app
from backend.reviewer import main as reviewer


def main():
    parser = argparse.ArgumentParser(description="Локальный стенд InfraFlow")
    parser.add_argument(
        "--git", action="store_true", help="Разрешить локальную услугу Git"
    )
    parser.add_argument("--reviewer", action="store_true", help="Создать согласующего")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    folder = Path(
        os.getenv(
            "INFRAFLOW_PORTABLE_HOME", str(Path.home() / ".infraflow" / "portable")
        )
    ).resolve()
    if (folder / "postgres.json").exists():
        raise SystemExit(
            "Для автономного запуска требуется отдельный каталог без PostgreSQL"
        )
    os.environ["INFRAFLOW_HOME"] = str(folder)
    os.environ.pop("INFRAFLOW_DATABASE_URL", None)
    os.environ["INFRAFLOW_LOCAL_GIT"] = "0"
    if args.reviewer:
        reviewer()
        return
    if args.git:
        if not shutil.which("git"):
            raise SystemExit(
                "Git не найден. Запустите InfraFlow.exe без параметров для режима Mock."
            )
        os.environ["INFRAFLOW_LOCAL_GIT"] = "1"
    print(f"InfraFlow · http://127.0.0.1:{args.port}/ · SQLite · {folder}", flush=True)
    uvicorn.run(
        app, host="127.0.0.1", port=args.port, loop="asyncio", http="h11", ws="none"
    )


if __name__ == "__main__":
    main()
