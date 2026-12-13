"""Read-only asynchronous coverage lookup for the historical replay calendar."""
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.services import ohlcv_store


async def coverage(instrument: str, resolution: str):
    """Return None for missing series. Allow the caller to fall back on DB errors."""
    path = Path(ohlcv_store._DB_PATH).resolve()
    engine = create_async_engine(
        "sqlite+aiosqlite:///" + path.as_uri() + "?mode=ro&uri=true",
        poolclass=NullPool,
    )
    symbol = instrument.upper()
    alias = ohlcv_store.INDEX_ALIASES.get(symbol, symbol)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(text("""
                SELECT earliest, latest FROM replay_bounds_v1
                WHERE symbol IN (:symbol, :alias) AND resolution IN (:resolution, '5m')
                ORDER BY (resolution=:resolution) DESC, (symbol=:symbol) DESC LIMIT 1
            """), {"symbol": symbol, "alias": alias, "resolution": resolution})
            return result.mappings().first()
    finally:
        await engine.dispose()
