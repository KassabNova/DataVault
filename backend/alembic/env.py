from logging.config import fileConfig
from pathlib import Path

from alembic import context
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import engine_from_config, pool

from app.database import Base
from app.db_tools import backup_database, should_backup_before
from app.models import game, card, price, sale, scan, customer, order, setting, catalog, job, sku, account, library, location, scan_batch, image  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _command_name() -> str | None:
    """Name of the Alembic command being run ("upgrade", "downgrade", ...).

    From the CLI it comes from the parsed arguments; programmatic callers
    (tests, scripts) can set config.attributes["command"].
    """
    if "command" in config.attributes:
        return config.attributes["command"]
    cmd = getattr(config.cmd_opts, "cmd", None)
    return cmd[0].__name__ if cmd else None


def _backup_if_needed(connection) -> None:
    url = connection.engine.url
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        return
    current = set(MigrationContext.configure(connection).get_current_heads())
    # Reading the version auto-begins a transaction. End it, or Alembic treats
    # the migrations as running inside an outer transaction and never commits.
    connection.rollback()
    heads = set(ScriptDirectory.from_config(config).get_heads())
    if not should_backup_before(_command_name(), current, heads):
        return
    label = "-".join(sorted(current)) or "empty"
    path = backup_database(Path(url.database), label=label)
    print(f"Backed up database to {path}")


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        _backup_if_needed(connection)
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
