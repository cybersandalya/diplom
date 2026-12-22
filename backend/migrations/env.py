from alembic import context

from backend.app.database import database


def run(connection):
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


if "connection" in context.config.attributes:
    run(context.config.attributes["connection"])
else:
    with database(owner=True).begin() as connection:
        run(connection)
