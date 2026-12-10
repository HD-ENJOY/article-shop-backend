import asyncio
from datetime import UTC, datetime

from amqp.exceptions import AMQPError, MessageNacked
from kombu.exceptions import OperationalError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.db import engine, session_factory
from app.messaging.celery_app import APPROVAL_TASK_NAME, celery_app
from app.messaging.models import OutboxEvent


async def publish_next_event() -> bool:
    async with session_factory.begin() as session:
        statement = (
            select(OutboxEvent)
            .where(
                OutboxEvent.published_at.is_(None),
                OutboxEvent.event_type == "article.approved",
            )
            .order_by(OutboxEvent.created_at, OutboxEvent.id)
            .limit(1)
            # A second publisher can take another row while this one is locked.
            .with_for_update(skip_locked=True)
        )
        event = await session.scalar(statement)

        if event is None:
            return False

        event_id = str(event.id)
        payload = {
            "eventId": event_id,
            "eventType": event.event_type,
            "data": event.payload,
        }

        # send_task uses blocking broker I/O, so run it outside the event loop.
        await asyncio.to_thread(
            celery_app.send_task,
            APPROVAL_TASK_NAME,
            kwargs={"payload": payload},
            task_id=event_id,
            # The outbox loop retries publication after a broker error.
            retry=False,
            mandatory=True,
            timeout=5,
            confirm_timeout=5,
        )

        # A failed publish rolls back the transaction and leaves the row pending.
        event.published_at = datetime.now(UTC)

    return True


async def main() -> None:
    try:
        while True:
            try:
                if not await publish_next_event():
                    await asyncio.sleep(1)
            except (AMQPError, MessageNacked, OperationalError, OSError, SQLAlchemyError) as error:
                print(f"Retrying in 5 seconds: {type(error).__name__}", flush=True)
                await asyncio.sleep(5)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
