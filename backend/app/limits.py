"""Shared Redis request limits when configured; bounded process-local fallback lives in main."""

import hashlib
import os
import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

_redis = (
    Redis.from_url(os.environ["REDIS_URL"], socket_timeout=0.3, socket_connect_timeout=0.3)
    if os.getenv("REDIS_URL")
    else None
)


async def shared_limit(host: str, bucket: str, limit: int) -> bool | None:
    if _redis is None:
        return None
    key = (
        f"careerpilot:rate:{bucket}:{hashlib.sha256(host.encode()).hexdigest()[:20]}:{int(time.time() // 60)}"
    )
    try:
        async with _redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, 120)
            count, _ = await pipe.execute()
        return count > limit
    except RedisError:
        return None
