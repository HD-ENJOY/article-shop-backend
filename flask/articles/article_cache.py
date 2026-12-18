import logging

from models import ArticleLike
from redis import Redis, RedisError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

LIKE_COUNT_TTL = 15


def like_count_key(article_id: int) -> str:
    return f"articles:{article_id}:likes"


def invalidate_like_count(redis_client: Redis | None, article_id: int) -> None:
    if redis_client is None:
        return

    try:
        redis_client.delete(like_count_key(article_id))
    except RedisError:
        logger.warning(
            "like_count_cache_invalidation_failed",
            extra={"article_id": article_id},
        )


def get_like_counts(
    session: Session, redis_client: Redis | None, article_ids: list[int]
) -> dict[int, int]:
    if not article_ids:
        return {}

    counts: dict[int, int] = {}
    cache_read_ok = False

    if redis_client is not None:
        keys = [like_count_key(article_id) for article_id in article_ids]
        try:
            values = redis_client.mget(keys)
        except RedisError:
            logger.warning("like_count_cache_read_failed")
        else:
            cache_read_ok = True

            for id, value in zip(article_ids, values, strict=True):
                if isinstance(value, str) and value.isdecimal():
                    counts[id] = int(value)

    missing_ids = (
        [id for id in article_ids if id not in counts] if counts else article_ids
    )

    if not missing_ids:
        return counts

    result = session.execute(
        select(ArticleLike.article_id, func.count())
        .where(ArticleLike.article_id.in_(missing_ids))
        .group_by(ArticleLike.article_id)
    )

    counts.update(dict.fromkeys(missing_ids, 0))
    counts.update({article_id: count for article_id, count in result})

    if redis_client is not None and cache_read_ok:
        try:
            with redis_client.pipeline(transaction=False) as pipeline:
                for article_id in missing_ids:
                    pipeline.set(
                        like_count_key(article_id),
                        counts[article_id],
                        ex=LIKE_COUNT_TTL,
                    )

                pipeline.execute()
        except RedisError:
            logger.warning("like_count_cache_write_failed")

    return counts
