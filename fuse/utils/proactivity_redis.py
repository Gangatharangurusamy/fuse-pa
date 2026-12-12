from upstash_redis import Redis

from config import settings


def get_redis() -> Redis:
    if not settings.UPSTASH_REDIS_URL:
        raise RuntimeError("UPSTASH_REDIS_URL is not configured")
    return Redis.from_url(settings.UPSTASH_REDIS_URL)


async def is_already_alerted(user_id: int, item_type: str, item_id: int) -> bool:
    redis = get_redis()
    key = f"alerted:{user_id}:{item_type}:{item_id}"
    return bool(await redis.exists(key))


async def mark_alerted(user_id: int, item_type: str, item_id: int) -> None:
    redis = get_redis()
    key = f"alerted:{user_id}:{item_type}:{item_id}"
    await redis.setex(key, 86400, "1")
