import logging

from models import ArticleLike
from redis import Redis, RedisError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

LIKE_COUNT_TTL = 15

# Versions must outlive in-flight readers, even after the count expires.
_INVALIDATE = """
redis.call('INCR', KEYS[2])
return redis.call('DEL', KEYS[1])
"""

_SET_IF_CURRENT = """
local version = redis.call('GET', KEYS[2]) or '0'
if version ~= ARGV[1] then
    return 0
end
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
return 1
"""


def like_count_key(article_id: int) -> str:
    return f"articles:{article_id}:likes"


def _version_key(article_id: int) -> str:
    return f"{like_count_key(article_id)}:version"


def invalidate_like_count(redis_client: Redis | None, article_id: int) -> None:
    if redis_client is None:
        return

    try:
        invalidate = redis_client.register_script(_INVALIDATE)
        invalidate(keys=[like_count_key(article_id), _version_key(article_id)])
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
    versions: dict[int, str | bytes] = {}

    if redis_client is not None:
        keys = [like_count_key(article_id) for article_id in article_ids]
        version_keys = [_version_key(article_id) for article_id in article_ids]
        try:
            # Read counts and their versions in a single Redis snapshot.
            values = redis_client.mget(keys + version_keys)
        except RedisError:
            logger.warning("like_count_cache_read_failed")
        else:
            size = len(article_ids)
            for article_id, value, version in zip(
                article_ids, values[:size], values[size:], strict=True
            ):
                if isinstance(value, str) and value.isdecimal():
                    counts[article_id] = int(value)
                else:
                    versions[article_id] = version if version is not None else "0"

    missing_ids = [article_id for article_id in article_ids if article_id not in counts]

    if not missing_ids:
        return counts

    result = session.execute(
        select(ArticleLike.article_id, func.count())
        .where(ArticleLike.article_id.in_(missing_ids))
        .group_by(ArticleLike.article_id)
    )

    counts.update(dict.fromkeys(missing_ids, 0))
    counts.update({article_id: count for article_id, count in result})

    if redis_client is not None and versions:
        try:
            set_if_current = redis_client.register_script(_SET_IF_CURRENT)
            with redis_client.pipeline(transaction=False) as pipeline:
                for article_id, version in versions.items():
                    set_if_current(
                        keys=[like_count_key(article_id), _version_key(article_id)],
                        args=[version, counts[article_id], LIKE_COUNT_TTL],
                        client=pipeline,
                    )

                pipeline.execute()
        except RedisError:
            logger.warning("like_count_cache_write_failed")

    return counts
