from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status, Query
from redis.asyncio import Redis
from sqlalchemy import select, delete, func, or_, literal
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.articles.cache import get_like_counts, invalidate_like_count
from app.articles.models import Article, ArticleLike
from app.articles.schemas import (
    ArticleResponse,
    CreateArticleRequest,
    UpdateArticleRequest
)
from app.articles.status import ArticleStatus
from app.db import CurrentSession
from app.users.dependencies import CurrentUser, OptionalCurrentUser
from app.users.models import User
from app.users.roles import Role

router = APIRouter(prefix="/articles", tags=["articles"])


async def require_writer(user: CurrentUser) -> None:
    if user.role != Role.WRITER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only writers can publish articles"
        )


def _article_response(
        article: Article,
        author: User,
        *,
        likes: int = 0,
        liked_by_me: bool = False
) -> ArticleResponse:
    full_name = " ".join(
        part for part in (author.first_name, author.last_name) if part
    )

    return ArticleResponse(
        id=article.id,
        title=article.title,
        excerpt=article.excerpt,
        price=float(article.price),
        publishedAt=article.published_at,
        likes=likes,
        likedByMe=liked_by_me,
        authorId=article.author_id,
        authorName=full_name or author.user_name
    )


async def _article_response_for_viewer(
        session: AsyncSession,
        article: Article,
        author: User,
        viewer_id: int
) -> ArticleResponse:
    statement = select(
        func.count(),
        func.count().filter(ArticleLike.user_id == viewer_id) > 0,
    ).where(ArticleLike.article_id == article.id)

    likes, liked_by_me = (await session.execute(statement)).one()

    return _article_response(
        article,
        author,
        likes=likes,
        liked_by_me=liked_by_me,
    )


@router.get(
    "",
    response_model=list[ArticleResponse],
    openapi_extra={"security": [{}]},
)
async def list_articles(
        session: CurrentSession,
        user: OptionalCurrentUser,
        request: Request,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0
) -> list[ArticleResponse]:
    if user is None:
        liked_by_me = literal(False)
    else:
        liked_by_me = (
            select(ArticleLike.article_id)
            .where(
                ArticleLike.article_id == Article.id,
                ArticleLike.user_id == user.id,
            )
            .correlate(Article)
            .exists()
        )

    statement = (
        select(Article, liked_by_me)
        .options(joinedload(Article.author))
        .where(
            Article.status == ArticleStatus.APPROVED,
            Article.is_deleted.is_(False),
        )
        .order_by(Article.published_at.desc(), Article.id.desc())
        .limit(limit)
        .offset(offset)
    )

    rows = (await session.execute(statement)).all()

    counts = await get_like_counts(
        session,
        request.app.state.redis_client,
        [article.id for article, _ in rows]
    )

    return [
        _article_response(
            article,
            article.author,
            likes=counts[article.id],
            liked_by_me=viewer_liked,
        )
        for article, viewer_liked in rows
    ]


@router.get(
    "/{article_id}",
    response_model=ArticleResponse,
)
async def get_article(
        article_id: int,
        session: CurrentSession,
        user: CurrentUser,
) -> ArticleResponse:
    article = await session.scalar(
        select(Article)
        .where(
            Article.id == article_id,
            Article.is_deleted.is_(False),
            or_(
                Article.status == ArticleStatus.APPROVED,
                Article.author_id == user.id,
            ),
        )
        .options(joinedload(Article.author))
    )

    if article is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found"
        )

    return await _article_response_for_viewer(session, article, article.author, user.id)


@router.post(
    "",
    response_model=ArticleResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_writer)],
)
async def create_article(
        data: CreateArticleRequest,
        user: CurrentUser,
        session: CurrentSession,
        request: Request,
        response: Response
) -> ArticleResponse:
    article = Article(
        title=data.title,
        excerpt=data.excerpt,
        price=data.price,
        author_id=user.id,
    )
    session.add(article)
    await session.flush()

    result = _article_response(article, user)
    location = request.url_for("get_article", article_id=article.id)

    await session.commit()
    response.headers["Location"] = str(location)
    return result


async def _get_active_article_for_update(
        session: CurrentSession,
        article_id: int,
) -> Article:
    article = await session.scalar(
        select(Article)
        .where(
            Article.id == article_id,
            Article.is_deleted.is_(False),
        )
        .with_for_update()
    )

    if article is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found")

    return article


async def _get_owned_article_for_update(
        session: AsyncSession,
        article_id: int,
        user_id: int
) -> Article:
    article = await _get_active_article_for_update(session, article_id)
    if article.author_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the author can modify this article",
        )

    return article


@router.put("/{article_id}", response_model=ArticleResponse)
async def update_article(
        article_id: int,
        data: UpdateArticleRequest,
        user: CurrentUser,
        session: CurrentSession,
) -> ArticleResponse:
    article = await _get_owned_article_for_update(session, article_id, user.id)

    current_content = (article.title, article.excerpt, article.price)
    new_content = (data.title, data.excerpt, data.price)

    if current_content != new_content:
        article.title = data.title
        article.excerpt = data.excerpt
        article.price = data.price
        article.status = ArticleStatus.DRAFT

    result = await _article_response_for_viewer(session, article, user, user.id)
    await session.commit()
    return result


@router.delete("/{article_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_article(
        article_id: int,
        user: CurrentUser,
        session: CurrentSession,
) -> Response:
    article = await _get_owned_article_for_update(session, article_id, user.id)

    article.is_deleted = True
    await session.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _set_article_like(
        session: AsyncSession,
        article_id: int,
        user: User,
        *,
        redis_client: Redis,
        liked: bool,
) -> ArticleResponse:
    article = await _get_active_article_for_update(session, article_id)

    if article.status != ArticleStatus.APPROVED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found")

    if liked:
        statement = (
            insert(ArticleLike)
            .values(article_id=article.id, user_id=user.id)
            .on_conflict_do_nothing(
                index_elements=[ArticleLike.article_id, ArticleLike.user_id],
            )
        )
    else:
        statement = delete(ArticleLike).where(
            ArticleLike.article_id == article.id,
            ArticleLike.user_id == user.id,
        )

    await session.execute(statement)

    author = await session.get_one(User, article.author_id)
    result = await _article_response_for_viewer(session, article, author, user.id)

    await session.commit()


    await invalidate_like_count(redis_client, article_id)

    return result


@router.put("/{article_id}/like", response_model=ArticleResponse)
async def like_article(
        article_id: int,
        user: CurrentUser,
        session: CurrentSession,
        request: Request,
) -> ArticleResponse:
    return await _set_article_like(session, article_id, user, redis_client=request.app.state.redis_client, liked=True)


@router.delete("/{article_id}/like", response_model=ArticleResponse)
async def unlike_article(
        article_id: int,
        user: CurrentUser,
        session: CurrentSession,
        request: Request,
) -> ArticleResponse:
    return await _set_article_like(session, article_id, user, redis_client=request.app.state.redis_client, liked=False)
