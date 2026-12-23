"""Запуск локального PostgreSQL 17 в отдельном проекте Compose."""

import json
import os
import secrets
import subprocess

from sqlalchemy import text

from .app.database import ROOT, data_dir, database, migrate


def prepare():
    if os.getenv("INFRAFLOW_DATABASE_URL"):
        raise SystemExit("Для внешней БД используйте alembic upgrade head")
    folder = data_dir()
    folder.mkdir(exist_ok=True, parents=True, mode=0o700)
    path = folder / "postgres.json"
    if not path.exists():
        with path.open("x") as f:
            json.dump(
                {
                    "port": 55432,
                    "platform_owner": secrets.token_hex(24),
                    "platform_app": secrets.token_hex(24),
                },
                f,
            )
    credentials = json.loads(path.read_text())
    env = dict(
        os.environ,
        POSTGRES_TAG="17-alpine",
        POSTGRES_PORT=str(credentials["port"]),
        POSTGRES_PASSWORD=credentials["platform_owner"],
        POSTGRES_DB="it_services",
        POSTGRES_USER="platform_owner",
    )
    subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            "compose.infra.yaml",
            "-p",
            "infraflow-portal",
            "up",
            "-d",
            "--wait",
            "postgres",
        ],
        check=True,
        env=env,
        cwd=ROOT,
    )
    engine = database(owner=True)
    initialize(engine, credentials["platform_app"])
    with database().connect() as conn:
        print("InfraFlow PostgreSQL", conn.scalar(text("select current_user")))


def initialize(engine, app_password):
    """Миграции и права для локального запуска и контейнера Compose."""
    migrate(engine)
    with engine.begin() as conn:
        if not conn.scalar(text("select 1 from pg_roles where rolname='platform_app'")):
            # Пароль из secrets.token_hex, в журнал SQL его не передаём.
            from psycopg import sql

            conn.connection.driver_connection.execute(
                sql.SQL("CREATE ROLE platform_app LOGIN PASSWORD {}").format(
                    sql.Literal(app_password)
                )
            )
        grant_app(conn)


def grant_app(conn):
    for grant in [
        "USAGE ON SCHEMA public",
        "SELECT, INSERT ON users, events, assignments",
        "SELECT, INSERT, UPDATE ON requests",
        "SELECT, UPDATE ON dispatch_state, workers",
        "SELECT, INSERT, DELETE ON reservations",
        "SELECT, INSERT, DELETE ON sessions",
        "USAGE ON ALL SEQUENCES IN SCHEMA public",
    ]:
        conn.execute(text("GRANT " + grant + " TO platform_app"))


if __name__ == "__main__":
    prepare()
