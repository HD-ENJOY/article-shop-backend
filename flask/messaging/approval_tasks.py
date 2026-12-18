import os
from functools import cache
from typing import Literal
from uuid import UUID

from celery.exceptions import Reject
from celery.utils.log import get_task_logger
from messaging.celery_app import APPROVAL_TASK_NAME, celery_app
from messaging.database import get_session_factory
from models import Article, ArticleApprovalNotice
from redis import Redis, RedisError
from redis_client import notice_channel
from sqlalchemy import select
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError

logger = get_task_logger(__name__)


class ApprovalData(BaseModel):
    article_id: int = Field(
        alias="articleId",
        gt=0,
    )

    status: Literal["approved"]


class ApprovalEvent(BaseModel):
    event_id: UUID = Field(alias="eventId")

    event_type: Literal["article.approved"] = Field(
        alias="eventType",
    )

    data: ApprovalData


@cache
def publisher() -> Redis | None:
    url = os.getenv("REDIS_URL")
    if url:
        return Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
    return None


def record_notice(event: ApprovalEvent) -> bool:
    statement = (
        insert(ArticleApprovalNotice)
        .values(
            event_id=event.event_id,
            article_id=event.data.article_id,
        )
        .on_conflict_do_nothing(
            index_elements=[ArticleApprovalNotice.event_id],
        )
        .returning(ArticleApprovalNotice.event_id)
    )

    session_factory = get_session_factory()

    with session_factory.begin() as session:
        inserted_id = session.scalar(statement)
        if inserted_id is None:
            return False
        author_id = session.scalar(
            select(Article.author_id).where(Article.id == event.data.article_id)
        )

    # Only notify after commit so subscribers can read the persisted notice.
    if author_id is not None:
        try:
            client = publisher()
            if client is not None:
                client.publish(notice_channel(author_id), str(inserted_id))
        except RedisError:
            logger.warning("Live notice unavailable. event_id=%s", inserted_id)
    return True


@celery_app.task(
    name=APPROVAL_TASK_NAME,
    bind=True,
    ignore_result=True,
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=5,
)
def record_approval(self, payload: dict[str, object]) -> None:
    try:
        event = ApprovalEvent.model_validate(payload)
    except ValidationError as error:
        logger.warning("Invalid approval event. task_id=%s", self.request.id)
        raise Reject("Invalid approval event", requeue=False) from error

    try:
        created = record_notice(event)
    except OperationalError as error:
        retries = self.request.retries
        if retries >= self.max_retries:
            logger.exception("Approval retries exhausted. event_id=%s", event.event_id)
            raise Reject("Approval retries exhausted", requeue=False) from error
        raise self.retry(exc=error, countdown=min(2 ** retries, 60))

    if created:
        logger.info(
            "Approval notice created. event_id=%s article_id=%s",
            event.event_id,
            event.data.article_id,
        )
    else:
        logger.info(
            "Approval notice already exists. event_id=%s",
            event.event_id,
        )
