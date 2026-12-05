import asyncio
import json
from typing import Literal
from uuid import UUID

import aio_pika
from aio_pika.abc import AbstractIncomingMessage
from pydantic import BaseModel, Field, ValidationError
from redis import RedisError
from redis.asyncio import Redis
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.db import session_factory, engine
from app.messaging.models import ArticleApprovalNotice
from app.messaging.redis_client import (
    APPROVAL_NOTICES_CHANNEL,
    create_redis_client
)
from app.settings import RabbitMQSettings


class ApprovalData(BaseModel):
    article_id: int = Field(alias="articleId", gt=0)
    status: Literal["approved"]


class ApprovalEvent(BaseModel):
    event_id: UUID = Field(alias="eventId")
    event_type: Literal["article.approved"] = Field(alias="eventType")
    data: ApprovalData


async def handle_message(
        message: AbstractIncomingMessage,
        redis_client: Redis,
) -> None:
    try:
        event = ApprovalEvent.model_validate_json(message.body)
    except ValidationError:
        print("Rejected an invalid approval message", flush=True)
        await message.reject(requeue=False)
        return

    statement = (
        insert(ArticleApprovalNotice)
        .values(event_id=event.event_id, article_id=event.data.article_id)
        .on_conflict_do_nothing(index_elements=[ArticleApprovalNotice.event_id])
        .returning(ArticleApprovalNotice.event_id)
    )

    try:
        async with session_factory.begin() as session:
            inserted_id = await session.scalar(statement)
    except SQLAlchemyError:
        print("Could not save the approval notice. Retrying in 5 seconds.", flush=True)
        await asyncio.sleep(5)
        await message.reject(requeue=True)
        return

    update = json.dumps({
        "eventId": str(event.event_id),
        "articleId": event.data.article_id,
    })

    try:
        async with asyncio.timeout(5):
            await redis_client.publish(APPROVAL_NOTICES_CHANNEL, update)
    except (RedisError, TimeoutError) as error:
        print(f"Redis notification failed: {type(error).__name__}", flush=True)

    await message.ack()

    if inserted_id is not None:
        print(f"Recorded approval for article {event.data.article_id}", flush=True)


async def main() -> None:
    try:
        settings = RabbitMQSettings()
        connection = await aio_pika.connect_robust(
            host=settings.rabbitmq_host,
            port=settings.rabbitmq_port,
            login=settings.rabbitmq_user,
            password=settings.rabbitmq_password.get_secret_value(),
            timeout=5,
        )

        async with connection, create_redis_client() as redis_client:
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=1)
            queue = await channel.declare_queue("article.events", durable=True)

            async with queue.iterator() as messages:
                async for message in messages:
                    await handle_message(message, redis_client)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
