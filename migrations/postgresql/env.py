"""Run PostgreSQL migrations with an explicit owner connection."""

from alembic import context

connection = context.config.attributes["connection"]
context.configure(connection=connection, version_table_schema="supportiq")
with context.begin_transaction():
    context.run_migrations()
