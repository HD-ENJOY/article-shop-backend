import asyncio

from redis import RedisError
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.articles.models import ArticleLike

LIKE_COUNT_TTL = 15


def _like_count_key(article_id: int) -> str:
    return f"articles:{article_id}:likes"


async def get_like_counts(
        session: AsyncSession,
        redis_client: Redis,
        article_ids: list[int]
) -> dict[int, int]:
    if not article_ids:
        return {}

    try:
        async with asyncio.timeout(0.5):
            cached_values = await redis_client.mget(
                [_like_count_key(article_id) for article_id in article_ids]
            )
    except (RedisError, TimeoutError):
        cached_values = None

    counts: dict[int, int] = {}

    if cached_values is not None:
        for article_id, value in zip(article_ids, cached_values, strict=True):
            if isinstance(value, str) and value.isdecimal():
                counts[article_id] = int(value)

    missing_ids = [article_id for article_id in article_ids if article_id not in counts]
    if not missing_ids:
        return counts

    statement = (
        select(ArticleLike.article_id, func.count())
        .where(ArticleLike.article_id.in_(missing_ids))
        .group_by(ArticleLike.article_id)
    )
    rows = await session.execute(statement)

    counts.update({article_id: 0 for article_id in missing_ids})
    counts.update({article_id: count for article_id, count in rows})

    if cached_values is not None:
        try:
            async with asyncio.timeout(0.5):
                async with redis_client.pipeline(transaction=False) as pipeline:
                    for article_id in missing_ids:
                        pipeline.set(
                            _like_count_key(article_id),
                            counts[article_id],
                            ex=LIKE_COUNT_TTL,
                        )

                    await pipeline.execute()
        except (RedisError, TimeoutError):
            pass

    return counts


async def invalidate_like_count(redis_client: Redis, article_id: int) -> None:
    try:
        async with asyncio.timeout(0.5):
            await redis_client.delete(_like_count_key(article_id))
    except (RedisError, TimeoutError):
        pass
