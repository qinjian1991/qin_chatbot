import os

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import URL

from backend.app.core.config import settings


os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

_checkpointer_pool: AsyncConnectionPool | None = None
_checkpointer: AsyncPostgresSaver | None = None


def _connection_string() -> str:
    return URL.create(
        drivername="postgresql",
        username=settings.database_user,
        password=settings.database_password.get_secret_value(),
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_name,
    ).render_as_string(hide_password=False)


async def open_checkpointer() -> AsyncPostgresSaver:
    global _checkpointer, _checkpointer_pool

    if _checkpointer is not None:
        return _checkpointer

    max_size = settings.database_pool_size + settings.database_max_overflow
    pool = AsyncConnectionPool(
        conninfo=_connection_string(),
        min_size=1,
        max_size=max(1, max_size),
        open=False,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
        check=AsyncConnectionPool.check_connection,
    )
    await pool.open()
    try:
        await pool.wait()
        checkpointer = AsyncPostgresSaver(pool)
        await checkpointer.setup()
    except Exception:
        await pool.close()
        raise
    _checkpointer_pool = pool
    _checkpointer = checkpointer
    return checkpointer


def get_checkpointer() -> AsyncPostgresSaver:
    if _checkpointer is None:
        raise RuntimeError("checkpointer is not initialized")
    return _checkpointer


async def close_checkpointer() -> None:
    global _checkpointer, _checkpointer_pool

    if _checkpointer_pool is not None:
        await _checkpointer_pool.close()
        _checkpointer_pool = None
        _checkpointer = None
