from typing import Literal
from uuid import UUID

from celery.utils.log import get_task_logger
from messaging.celery_app import APPROVAL_TASK_NAME, celery_app
from messaging.database import get_session_factory
from models import ArticleApprovalNotice
from pydantic import BaseModel, Field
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

    return inserted_id is not None


@celery_app.task(
    name=APPROVAL_TASK_NAME,
    ignore_result=True,
    acks_late=True,
    reject_on_worker_lost=True,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=5,
)
def record_approval(payload: dict[str, object]) -> None:
    event = ApprovalEvent.model_validate(payload)

    created = record_notice(event)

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
