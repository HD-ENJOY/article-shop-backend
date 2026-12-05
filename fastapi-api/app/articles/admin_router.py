from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from starlette import status

from app.articles.models import Article
from app.articles.status import ArticleStatus
from app.db import CurrentSession
from app.messaging.models import OutboxEvent, ArticleApprovalNotice
from app.users.dependencies import CurrentUser
from app.users.roles import Role

router = APIRouter(prefix="/admin/articles", tags=["admin articles"])


async def require_moderator(user: CurrentUser) -> None:
    if user.role not in [Role.APPROVER, Role.ADMIN]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)


class AdminArticleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    excerpt: str
    price: float
    author_id: int = Field(serialization_alias="authorId")
    status: ArticleStatus


class ApprovalNoticeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: UUID = Field(serialization_alias="eventId")
    article_id: int = Field(serialization_alias="articleId")
    recorded_at: datetime = Field(serialization_alias="recordedAt")


@router.get(
    "",
    response_model=list[AdminArticleResponse],
    dependencies=[Depends(require_moderator)],
)
async def list_moderation_articles(
        session: CurrentSession
) -> list[AdminArticleResponse]:
    statement = (
        select(Article)
        .where(Article.is_deleted.is_(False))
        .order_by(Article.id.desc())
    )
    articles = (await session.scalars(statement)).all()
    return [AdminArticleResponse.model_validate(article) for article in articles]


@router.put(
    "/{article_id}/approval",
    response_model=AdminArticleResponse,
    dependencies=[Depends(require_moderator)],
)
async def approve_article(
        article_id: int,
        session: CurrentSession
) -> AdminArticleResponse:
    statement = (
        select(Article)
        .where(
            Article.id == article_id,
            Article.is_deleted.is_(False)
        )
        .with_for_update()
    )
    article = await session.scalar(statement)

    if article is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found"
        )

    if article.status == ArticleStatus.DRAFT:
        approved_status = ArticleStatus.APPROVED
        article.status = approved_status
        session.add(OutboxEvent(
            event_type="article.approved",
            payload={
                "articleId": article.id,
                "status": approved_status.value,
            }
        ))

    await session.commit()
    return AdminArticleResponse.model_validate(article)


@router.get(
    "/approval-notices",
    response_model=list[ApprovalNoticeResponse],
    dependencies=[Depends(require_moderator)],
)
async def list_approval_notices(
        session: CurrentSession
) -> list[ApprovalNoticeResponse]:
    statement = (
        select(ArticleApprovalNotice)
        .order_by(
            ArticleApprovalNotice.recorded_at.desc(),
            ArticleApprovalNotice.event_id.desc(),
        )
        .limit(5)
    )

    notices = await session.scalars(statement)
    return [ApprovalNoticeResponse.model_validate(notice) for notice in notices]
