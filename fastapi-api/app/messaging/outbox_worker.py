import asyncio
import json
import os
from datetime import datetime, UTC

import aio_pika
from aio_pika.abc import AbstractExchange
from aiormq import AMQPException, ChannelInvalidStateError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.db import session_factory, engine
from app.messaging.models import OutboxEvent
from app.settings import RabbitMQSettings


async def publish_next_event(exchange: AbstractExchange) -> bool:
    async with session_factory.begin() as session:
        statement = (
            select(OutboxEvent)
            .where(OutboxEvent.published_at.is_(None))
            .order_by(OutboxEvent.created_at, OutboxEvent.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        event = await session.scalar(statement)

        if event is None:
            return False

        event_id = str(event.id)
        body = json.dumps({
            "eventId": event_id,
            "eventType": event.event_type,
            "data": event.payload,
        }).encode("utf-8")

        message = aio_pika.Message(
            body=body,
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=event_id
        )

        async with asyncio.timeout(5):
            await exchange.publish(
                message,
                routing_key=event.event_type,
                mandatory=True,
            )

        event.published_at = datetime.now(UTC)

    return True


async def run_connection(settings: RabbitMQSettings) -> None:
    connection = await aio_pika.connect(
        host=settings.rabbitmq_host,
        port=settings.rabbitmq_port,
        login=settings.rabbitmq_user,
        password=settings.rabbitmq_password.get_secret_value(),
        timeout=5
    )

    async with connection:
        channel = await connection.channel(
            publisher_confirms=True,
            on_return_raises=True,
        )
        exchange = await channel.declare_exchange(
            "article.events",
            aio_pika.ExchangeType.DIRECT,
            durable=True,
        )
        queue = await channel.declare_queue("article.events", durable=True)
        await queue.bind(exchange, routing_key="article.approved")

        while True:
            if not await publish_next_event(exchange):
                await asyncio.sleep(1)


async def main() -> None:
    settings = RabbitMQSettings()
    try:
        while True:
            try:
                await run_connection(settings)
            except (
                    AMQPException,
                    ChannelInvalidStateError,
                    OSError,
                    TimeoutError,
                    SQLAlchemyError,
            ) as error:
                print(f"Retrying in 5 seconds: {type(error).__name__}", flush=True)
                await asyncio.sleep(5)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
