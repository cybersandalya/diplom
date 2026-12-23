"""Локальное создание отдельной учётной записи согласующего."""

import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy import MetaData, Table
from sqlalchemy.exc import IntegrityError

from .app.database import database, migrate
from .app.portal import Credentials, hasher


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--admin", action="store_true")
    admin = parser.parse_args().admin
    role = "admin" if admin else "approver"
    label = "администратора" if admin else "согласующего"
    engine = database()
    if engine.dialect.name == "sqlite":
        migrate(engine)
    try:
        values = Credentials(
            email=input(f"Почта {label}: ").strip(),
            password=getpass("Новый пароль (10–128 символов): "),
        )
    except ValidationError:
        raise SystemExit("Проверьте формат почты и длину пароля.") from None
    users = Table("users", MetaData(), autoload_with=engine)
    try:
        with engine.begin() as conn:
            conn.execute(
                users.insert().values(
                    email=str(values.email).lower(),
                    password_hash=hasher.hash(values.password.get_secret_value()),
                    role=role,
                )
            )
    except IntegrityError:
        raise SystemExit("Адрес уже занят. Нужен отдельный аккаунт.") from None
    print("Аккаунт создан. Войдите в портал в другом браузере или приватном окне.")


if __name__ == "__main__":
    main()
