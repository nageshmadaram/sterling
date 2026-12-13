"""Optional short-lived cache for shared historical market-calendar data."""
import hashlib
import json
import os
from functools import lru_cache


@lru_cache(maxsize=1)
def client():
    url = os.environ.get("STERLING_REPLAY_REDIS_URL")
    if not url:
        return None
    from redis.asyncio import Redis
    return Redis.from_url(url, socket_connect_timeout=0.2, socket_timeout=0.2)


def key(database, instrument, resolution):
    identity = json.dumps([str(database), instrument.upper(), resolution])
    return "sterling:replay:dates:v1:" + hashlib.sha256(identity.encode()).hexdigest()


async def read(name, model):
    try:
        cache = client()
        if cache is not None:
            data = await cache.get(name)
            if data is not None:
                return model.model_validate_json(data)
    except Exception:
        pass
    return None


async def write(name, result):
    try:
        cache = client()
        if cache is not None and result.source == "store":
            await cache.set(name, result.model_dump_json(), ex=15)
    except Exception:
        pass
