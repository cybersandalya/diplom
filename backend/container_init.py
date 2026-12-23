"""Однократная подготовка БД перед запуском приложения в Docker Compose."""

import os
import secrets
from pathlib import Path

from .app.database import database
from .bootstrap import initialize


def main():
    if os.getenv("INFRAFLOW_DB_SECRETS") != "/run/owner" or os.getenv(
        "INFRAFLOW_DATABASE_URL"
    ):
        raise SystemExit("Используйте сервис migrate из compose.yaml")
    key = Path("/run/app/platform_app")
    if not key.exists():
        tmp = key.with_suffix(".tmp")
        tmp.write_text(secrets.token_hex(32), encoding="ascii")
        tmp.chmod(0o400)
        # UID пользователя portal задан в Dockerfile.
        os.chown(tmp, 10001, -1)
        tmp.replace(key)
    engine = database(owner=True)
    try:
        initialize(engine, key.read_text(encoding="ascii"))
    finally:
        engine.dispose()
    print("Схема InfraFlow и роль приложения готовы.")


if __name__ == "__main__":
    main()
