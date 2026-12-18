import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime

from amqp.exceptions import AMQPError, MessageNacked
from kombu.exceptions import OperationalError
from messaging.celery_app import APPROVAL_TASK_NAME, celery_app
from messaging.database import get_session_factory
from models import OutboxEvent
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)


def publish_approval(payload: dict[str, object]) -> None:
    event_id = str(payload["eventId"])

    celery_app.send_task(
        APPROVAL_TASK_NAME,
        kwargs={"payload": payload},
        task_id=event_id,
        retry=False,
        mandatory=True,
        timeout=5,
        confirm_timeout=5,
    )


def publish_next_event(
    session_factory: sessionmaker[Session],
    publish: Callable[[dict[str, object]], None],
) -> bool:
    with session_factory.begin() as session:
        statement = (
            select(OutboxEvent)
            .where(
                OutboxEvent.published_at.is_(None),
                OutboxEvent.event_type == "article.approved",
            )
            .order_by(
                OutboxEvent.created_at,
                OutboxEvent.id,
            )
            .limit(1)
            .with_for_update(skip_locked=True)
        )

        event = session.scalar(statement)

        if event is None:
            return False

        event_id = str(event.id)

        payload = {
            "eventId": event_id,
            "eventType": event.event_type,
            "data": event.payload,
        }

        publish(payload)

        event.published_at = datetime.now(UTC)

    logger.info(
        "Outbox event published. event_id=%s",
        event_id,
    )

    return True



def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    session_factory = get_session_factory()

    logger.info("Outbox worker started")

    while True:
        try:
            published = publish_next_event(
                session_factory=session_factory,
                publish=publish_approval,
            )

            if not published:
                time.sleep(1)

        except (
            AMQPError,
            MessageNacked,
            OperationalError,
            OSError,
            SQLAlchemyError,
        ) as error:
            logger.exception(
                "Outbox publication failed. Retrying in 5 seconds. error=%s",
                type(error).__name__,
            )

            time.sleep(5)


if __name__ == "__main__":
    main()
