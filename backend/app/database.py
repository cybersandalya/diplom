import json
import os
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[2]


def data_dir():
    # Личные данные не попадают в синхронизируемый каталог исходников.
    return Path(os.getenv("INFRAFLOW_HOME", str(Path.home() / ".infraflow"))).resolve()


def database(owner=False):
    url = os.getenv("INFRAFLOW_DATABASE_URL")
    secrets_dir = os.getenv("INFRAFLOW_DB_SECRETS")
    if not url and secrets_dir:
        role = "platform_owner" if owner else "platform_app"
        password = (Path(secrets_dir) / role).read_text(encoding="ascii").strip()
        url = URL.create(
            "postgresql+psycopg",
            username=role,
            password=password,
            host="postgres",
            database="it_services",
        )
    config = data_dir() / "postgres.json"
    if not url and config.is_file():
        credentials = json.loads(config.read_text())
        role = "platform_owner" if owner else "platform_app"
        url = URL.create(
            "postgresql+psycopg",
            username=role,
            password=credentials[role],
            host="127.0.0.1",
            port=credentials["port"],
            database="it_services",
        )
    if not url:
        data_dir().mkdir(exist_ok=True, parents=True, mode=0o700)
        url = URL.create("sqlite", database=str(data_dir() / "portal.sqlite3"))
    engine = create_engine(url)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def configure(db, _):
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA busy_timeout=10000")

    return engine


@contextmanager
def dispatcher_lock(engine):
    """Второй API не должен считать живые задания остатками аварии."""
    busy = "Для этой базы уже запущен диспетчер InfraFlow"
    if engine.dialect.name == "postgresql":
        # Сеансовая блокировка не требует держать открытую транзакцию.
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            if not conn.exec_driver_sql(
                "SELECT pg_try_advisory_lock(31001)"
            ).scalar_one():
                raise RuntimeError(busy)
            try:
                yield
            finally:
                conn.exec_driver_sql("SELECT pg_advisory_unlock(31001)")
        return

    # SQLite на локальном диске. ОС снимает блокировку при выходе процесса.
    path = Path(engine.url.database).resolve()
    with open(str(path) + ".lock", "a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(busy) from exc
        yield


def migrate(engine, revision="head"):
    cfg = Config(str(ROOT / "alembic.ini"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, revision)
