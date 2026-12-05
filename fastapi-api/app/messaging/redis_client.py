from redis.asyncio import Redis

from app.settings import RedisSettings

APPROVAL_NOTICES_CHANNEL = "admin.article.approval_notices"


def create_redis_client() -> Redis:
    settings = RedisSettings()
    return Redis.from_url(
        str(settings.redis_url),
        decode_responses=True
    )
