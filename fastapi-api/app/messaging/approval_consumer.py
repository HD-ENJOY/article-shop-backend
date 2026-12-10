import asyncio

import aio_pika
from aio_pika.abc import AbstractIncomingMessage
from pydantic import ValidationError
from redis.asyncio import Redis
from sqlalchemy.exc import SQLAlchemyError

from app.db import engine
from app.messaging.approval_tasks import ApprovalEvent, record_and_publish_notice
from app.messaging.redis_client import create_redis_client
from app.settings import RabbitMQSettings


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

    try:
        await record_and_publish_notice(event, redis_client)
    except SQLAlchemyError:
        print("Could not save the approval notice. Retrying in 5 seconds.", flush=True)
        await asyncio.sleep(5)
        await message.reject(requeue=True)
        return

    await message.ack()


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
