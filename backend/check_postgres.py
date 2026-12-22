"""Проверка миграций и API на одноразовой локальной базе."""

import os
import subprocess
import sys

from sqlalchemy import create_engine

from .app.database import database
from .bootstrap import grant_app


def main():
    if os.getenv("INFRAFLOW_DATABASE_URL"):
        raise SystemExit(
            "Используйте только локальную установку через backend.bootstrap"
        )
    url = database(owner=True).url
    if url.host != "127.0.0.1" or url.database != "it_services":
        raise SystemExit("Сначала запустите backend.bootstrap")
    test_url = url.set(database="infraflow_test").render_as_string(hide_password=False)
    env = dict(os.environ, INFRAFLOW_DATABASE_URL=test_url)
    with (
        database(owner=True)
        .connect()
        .execution_options(isolation_level="AUTOCOMMIT") as conn
    ):
        # При конфликте имён выходим до try и не затрагиваем существующую БД.
        conn.exec_driver_sql("CREATE DATABASE infraflow_test")
        try:
            for action, target in [
                ("upgrade", "head"),
                ("downgrade", "base"),
                ("upgrade", "head"),
            ]:
                subprocess.run(
                    [sys.executable, "-m", "alembic", action, target],
                    check=True,
                    env=env,
                )
            migration_engine = create_engine(test_url)
            try:
                with migration_engine.begin() as test_conn:
                    grant_app(test_conn)
            finally:
                migration_engine.dispose()
            app_url = (
                database()
                .url.set(database="infraflow_test")
                .render_as_string(hide_password=False)
            )
            env.update(INFRAFLOW_DATABASE_URL=app_url, INFRAFLOW_TEST_URL=app_url)
            subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "tests/test_portal.py"],
                check=True,
                env=env,
            )
        finally:
            conn.exec_driver_sql("DROP DATABASE infraflow_test")


if __name__ == "__main__":
    main()
