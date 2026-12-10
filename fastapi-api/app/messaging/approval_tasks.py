import asyncio
import json
from time import sleep
from typing import Literal
from uuid import UUID

from celery.exceptions import Reject
from celery.utils.log import get_task_logger
from pydantic import BaseModel, Field
from redis import RedisError
from redis.asyncio import Redis
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.db import engine, session_factory
from app.messaging.celery_app import APPROVAL_TASK_NAME, celery_app
from app.messaging.models import ArticleApprovalNotice
from app.messaging.redis_client import APPROVAL_NOTICES_CHANNEL, create_redis_client

logger = get_task_logger(__name__)


class ApprovalData(BaseModel):
    article_id: int = Field(alias="articleId", gt=0)
    status: Literal["approved"]


class ApprovalEvent(BaseModel):
    event_id: UUID = Field(alias="eventId")
    event_type: Literal["article.approved"] = Field(alias="eventType")
    data: ApprovalData


async def record_and_publish_notice(event: ApprovalEvent, redis_client: Redis) -> None:
    statement = (
        insert(ArticleApprovalNotice)
        .values(event_id=event.event_id, article_id=event.data.article_id)
        # RabbitMQ can redeliver the same task, so deduplicate by event ID.
        .on_conflict_do_nothing(index_elements=[ArticleApprovalNotice.event_id])
    )

    # Commit the durable notice before attempting live delivery.
    async with session_factory.begin() as session:
        await session.execute(statement)

    update = json.dumps({
        "eventId": str(event.event_id),
        "articleId": event.data.article_id,
    })

    try:
        async with asyncio.timeout(5):
            await redis_client.publish(APPROVAL_NOTICES_CHANNEL, update)
    except (RedisError, TimeoutError) as error:
        logger.warning(
            "Redis notification failed for event %s: %s",
            event.event_id,
            type(error).__name__,
        )


async def run_approval(event: ApprovalEvent) -> None:
    try:
        async with create_redis_client() as redis_client:
            await record_and_publish_notice(event, redis_client)
    finally:
        # Close pooled DB connections before asyncio.run closes this task's loop.
        await engine.dispose()


@celery_app.task(
    name=APPROVAL_TASK_NAME,
    # Acknowledge after processing and requeue if the worker process is lost.
    acks_late=True,
    reject_on_worker_lost=True,
)
def process_article_approval(payload: dict) -> None:
    event = ApprovalEvent.model_validate(payload)

    try:
        # Celery runs a synchronous function, while the database client is async.
        asyncio.run(run_approval(event))
    except SQLAlchemyError as error:
        logger.warning("Could not save event %s. Requeueing in 5 seconds.", event.event_id)
        sleep(5)
        # Put the current delivery back instead of publishing another task.
        raise Reject(str(error), requeue=True) from error
