from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.articles.models import Article
from app.articles.schemas import ArticleResponse, CreateArticleRequest
from app.db import CurrentSession
from app.users.dependencies import CurrentUser, get_current_user
from app.users.models import User
from app.users.roles import Role

from app.articles.schemas import (
    ArticleResponse,
    CreateArticleRequest,
    UpdateArticleRequest
)

router = APIRouter(prefix="/articles", tags=["articles"])


async def require_writer(user: CurrentUser) -> None:
    if user.role != Role.WRITER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only writers can publish articles"
        )


def _article_response(article: Article, author: User) -> ArticleResponse:
    full_name = " ".join(
        part for part in (author.first_name, author.last_name) if part
    )

    return ArticleResponse(
        id=article.id,
        title=article.title,
        excerpt=article.excerpt,
        price=float(article.price),
        publishedAt=article.published_at,
        likes=0,
        likedByMe=False,
        authorId=article.author_id,
        authorName=full_name or author.user_name
    )


@router.get(
    "/{article_id}",
    response_model=ArticleResponse,
    dependencies=[Depends(get_current_user)],
)
async def get_article(
        article_id: int,
        session: CurrentSession
) -> ArticleResponse:
    article = await session.scalar(
        select(Article)
        .where(
            Article.id == article_id,
            Article.is_deleted.is_(False),
        )
        .options(joinedload(Article.author))
    )

    if article is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found"
        )

    return _article_response(article, article.author)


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


async def _get_owned_article_for_update(
        session: CurrentSession,
        article_id: int,
        user_id: int
) -> Article:
    statement = (
        select(Article)
        .where(
            Article.id == article_id,
            Article.is_deleted.is_(False),
        )
        .with_for_update()
    )

    article = await session.scalar(statement)

    if article is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found"
        )

    if article.author_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only author can modify this articles"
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

    article.title = data.title
    article.excerpt = data.excerpt
    article.price = data.price

    await session.commit()
    return _article_response(article, user)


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
