import logging
from decimal import Decimal

from db import get_session
from flask.typing import ResponseReturnValue
from flask_smorest import Blueprint, abort
from marshmallow import (
    RAISE,
    Schema,
    ValidationError,
    fields,
    pre_load,
    validate,
    validates_schema,
)
from models import Article, ArticleLike, ArticleStatus, OutboxEvent, Permission, User
from redis_client import get_redis
from sqlalchemy import func, literal, or_, select
from sqlalchemy.orm import Session, joinedload
from users.dependencies import load_current_user, require_permissions

from articles.article_cache import get_like_counts, invalidate_like_count
from flask import g, request, url_for

logger = logging.getLogger(__name__)
articles_bp = Blueprint("articles", __name__, url_prefix="/articles")
moderation_bp = Blueprint("moderation", __name__, url_prefix="/admin/articles")
moderation_bp.before_request(load_current_user)


def validate_price(price: Decimal) -> None:
    if not 0 <= price <= Decimal("99999999.99"):
        raise ValidationError("Price must be between 0 and 99999999.99.")
    if price != price.quantize(Decimal("0.01")):
        raise ValidationError("Price must have at most two decimal places.")


class ArticleRequestSchema(Schema):
    class Meta:
        unknown = RAISE

    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    excerpt = fields.String(required=True, validate=validate.Length(min=1, max=500))
    price = fields.Decimal(required=True, validate=validate_price)

    @pre_load
    def strip_text(self, data, **kwargs):
        if isinstance(data, dict):
            return {
                key: value.strip()
                if key in ("title", "excerpt") and isinstance(value, str)
                else value
                for key, value in data.items()
            }
        return data


class ArticleResponseSchema(Schema):
    id = fields.Integer(required=True)
    title = fields.String(required=True)
    excerpt = fields.String(required=True)
    price = fields.Float(required=True)
    published_at = fields.DateTime(data_key="publishedAt", required=True)
    author_id = fields.Integer(data_key="authorId", required=True)
    author_name = fields.String(data_key="authorName", required=True)
    likes = fields.Integer(required=True)
    liked_by_me = fields.Boolean(data_key="likedByMe", required=True)


class ModerationArticleSchema(Schema):
    id = fields.Integer(required=True)
    title = fields.String(required=True)
    excerpt = fields.String(required=True)
    price = fields.Float(required=True)
    author_id = fields.Integer(data_key="authorId", required=True)
    status = fields.Enum(ArticleStatus, by_value=True, required=True)


class ArticleListQuerySchema(Schema):
    q = fields.String(validate=validate.Length(min=1, max=200))
    author_id = fields.Integer(
        data_key="authorId", validate=validate.Range(min=1, max=2_147_483_647)
    )
    min_price = fields.Decimal(data_key="minPrice", validate=validate_price)
    max_price = fields.Decimal(data_key="maxPrice", validate=validate_price)
    limit = fields.Integer(load_default=20, validate=validate.Range(min=1, max=100))
    offset = fields.Integer(load_default=0, validate=validate.Range(min=0))

    @validates_schema
    def validate_price_range(self, data, **kwargs) -> None:
        minimum = data.get("min_price")
        maximum = data.get("max_price")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValidationError(
                "Must be greater than or equal to minPrice.", "max_price"
            )


@articles_bp.before_request
def authenticate_article_request() -> ResponseReturnValue | None:
    if (
        request.endpoint == "articles.list_articles"
        and "Authorization" not in request.headers
    ):
        return None
    return load_current_user()


def _article_response(
    article: Article, author: User, likes: int = 0, liked_by_me: bool = False
) -> dict[str, object]:
    full_name = " ".join(part for part in (author.first_name, author.last_name) if part)
    return {
        "id": article.id,
        "title": article.title,
        "excerpt": article.excerpt,
        "price": article.price,
        "published_at": article.published_at,
        "author_id": article.author_id,
        "author_name": full_name or author.user_name,
        "likes": likes,
        "liked_by_me": liked_by_me,
    }


def _get_active_article_for_update(session: Session, article_id: int) -> Article:
    article = session.scalar(
        select(Article)
        .where(Article.id == article_id, Article.is_deleted.is_(False))
        .with_for_update()
    )
    if article is None:
        abort(404, message="Article not found")
    return article


def _get_owned_article(session: Session, article_id: int, user: User) -> Article:
    article = _get_active_article_for_update(session, article_id)
    if article.author_id != user.id:
        abort(403, message="Only the author can modify this article")
    return article


def _liked_by_me(article_id, viewer_id: int | None):
    if viewer_id is None:
        return literal(False)

    return (
        select(ArticleLike.article_id)
        .where(
            ArticleLike.article_id == article_id,
            ArticleLike.user_id == viewer_id,
        )
        .exists()
    )


def _like_fields(article_id, viewer_id: int | None):
    likes = (
        select(func.count())
        .where(ArticleLike.article_id == article_id)
        .scalar_subquery()
    )
    return likes, _liked_by_me(article_id, viewer_id)


def _article_with_likes(
    session: Session, article: Article, author: User, viewer_id: int
):
    likes, liked = session.execute(select(*_like_fields(article.id, viewer_id))).one()
    return _article_response(article, author, likes, liked)


@articles_bp.get("")
@articles_bp.doc(security=[{}, {"bearerAuth": []}])
@articles_bp.alt_response(401, description="Invalid access token")
@articles_bp.arguments(ArticleListQuerySchema, location="query", as_kwargs=True)
@articles_bp.response(200, ArticleResponseSchema(many=True))
def list_articles(
    limit: int,
    offset: int,
    q: str | None = None,
    author_id: int | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
) -> list[dict[str, object]]:
    session = get_session()
    viewer: User | None = g.get("current_user")
    viewer_id = viewer.id if viewer is not None else None

    statement = (
        select(
            Article,
            _liked_by_me(Article.id, viewer_id),
        )
        .options(joinedload(Article.author))
        .where(
            Article.is_deleted.is_(False),
            Article.status == ArticleStatus.APPROVED,
        )
    )
    if q is not None:
        statement = statement.where(Article.title.icontains(q, autoescape=True))
    if author_id is not None:
        statement = statement.where(Article.author_id == author_id)
    if min_price is not None:
        statement = statement.where(Article.price >= min_price)
    if max_price is not None:
        statement = statement.where(Article.price <= max_price)

    statement = statement.order_by(Article.published_at.desc(), Article.id.desc())
    rows = session.execute(
        statement.limit(limit).offset(offset)
    ).all()
    article_ids = [
        article.id
        for article, _ in rows
    ]

    counts = get_like_counts(
        session=session,
        redis_client=get_redis(),
        article_ids=article_ids
    )

    return [
        _article_response(
            article,
            article.author,
            counts[article.id],
            liked,
        )
        for article, liked in rows
    ]


@articles_bp.get("/<int:article_id>")
@require_permissions(Permission.READ_ARTICLES)
@articles_bp.response(200, ArticleResponseSchema)
@articles_bp.alt_response(404, description="Article not found")
def get_article(article_id: int) -> dict[str, object]:
    user: User = g.current_user
    article = get_session().scalar(
        select(Article)
        .options(joinedload(Article.author))
        .where(
            Article.id == article_id,
            Article.is_deleted.is_(False),
            or_(Article.status == ArticleStatus.APPROVED, Article.author_id == user.id),
        )
    )
    if article is None:
        abort(404, message="Article not found")
    return _article_with_likes(get_session(), article, article.author, user.id)


@articles_bp.post("")
@require_permissions(Permission.CREATE_ARTICLES)
@articles_bp.arguments(ArticleRequestSchema, as_kwargs=True)
@articles_bp.response(
    201, ArticleResponseSchema, headers={"Location": {"schema": {"type": "string"}}}
)
def create_article(
    title: str, excerpt: str, price: Decimal
) -> tuple[dict[str, object], int, dict[str, str]]:
    user: User = g.current_user
    session = get_session()
    article = Article(title=title, excerpt=excerpt, price=price, author_id=user.id)
    session.add(article)
    session.flush()
    result = _article_response(article, user)
    location = url_for("articles.get_article", article_id=article.id)
    session.commit()
    logger.info("article_created", extra={"article_id": result["id"]})
    return result, 201, {"Location": location}


@articles_bp.put("/<int:article_id>")
@require_permissions(Permission.EDIT_OWN_ARTICLES)
@articles_bp.arguments(ArticleRequestSchema, as_kwargs=True)
@articles_bp.response(200, ArticleResponseSchema)
@articles_bp.alt_response(404, description="Article not found")
def update_article(
    article_id: int, title: str, excerpt: str, price: Decimal
) -> dict[str, object]:
    user: User = g.current_user
    session = get_session()
    article = _get_owned_article(session, article_id, user)
    changed = (article.title, article.excerpt, article.price) != (title, excerpt, price)
    if changed:
        article.title, article.excerpt, article.price = title, excerpt, price
        article.status = ArticleStatus.DRAFT
    result = _article_with_likes(session, article, user, user.id)
    session.commit()
    if changed:
        logger.info("article_updated", extra={"article_id": article_id})
    return result


@articles_bp.delete("/<int:article_id>")
@require_permissions(Permission.DELETE_OWN_ARTICLES)
@articles_bp.response(204)
@articles_bp.alt_response(404, description="Article not found")
def delete_article(article_id: int) -> tuple[str, int]:
    user: User = g.current_user
    session = get_session()
    article = _get_owned_article(session, article_id, user)
    article.is_deleted = True
    session.commit()
    logger.info("article_deleted", extra={"article_id": article_id})
    return "", 204


def _set_article_like(article_id: int, liked: bool) -> dict[str, object]:
    user: User = g.current_user
    session = get_session()
    article = _get_active_article_for_update(session, article_id)
    if article.status != ArticleStatus.APPROVED:
        abort(404, message="Article not found")

    # All like mutations for this article hold the same article row lock.
    existing = session.get(ArticleLike, (article_id, user.id))
    changed = (existing is not None) != liked
    if liked and existing is None:
        session.add(ArticleLike(article_id=article_id, user_id=user.id))
    elif not liked and existing is not None:
        session.delete(existing)

    author = session.get_one(User, article.author_id)
    session.flush()
    result = _article_with_likes(session, article, author, user.id)
    session.commit()
    if changed:
        invalidate_like_count(get_redis(), article_id)
        logger.info(
            "article_liked" if liked else "article_unliked",
            extra={"article_id": article_id},
        )
    return result


@articles_bp.put("/<int:article_id>/like")
@require_permissions(Permission.LIKE_ARTICLES)
@articles_bp.response(200, ArticleResponseSchema)
@articles_bp.alt_response(404, description="Article not found")
def like_article(article_id: int) -> dict[str, object]:
    return _set_article_like(article_id, liked=True)


@articles_bp.delete("/<int:article_id>/like")
@require_permissions(Permission.LIKE_ARTICLES)
@articles_bp.response(200, ArticleResponseSchema)
@articles_bp.alt_response(404, description="Article not found")
def unlike_article(article_id: int) -> dict[str, object]:
    return _set_article_like(article_id, liked=False)


@moderation_bp.get("")
@require_permissions(Permission.MODERATE_ARTICLES)
@moderation_bp.response(200, ModerationArticleSchema(many=True))
def list_moderation_articles() -> list[dict[str, object]]:
    articles = get_session().scalars(
        select(Article).where(Article.is_deleted.is_(False)).order_by(Article.id.desc())
    )
    return [_moderation_response(article) for article in articles]


def _moderation_response(article: Article) -> dict[str, object]:
    return {
        "id": article.id,
        "title": article.title,
        "excerpt": article.excerpt,
        "price": article.price,
        "author_id": article.author_id,
        "status": article.status,
    }


@moderation_bp.put("/<int:article_id>/approval")
@require_permissions(Permission.APPROVE_ARTICLES)
@moderation_bp.response(200, ModerationArticleSchema)
@moderation_bp.alt_response(404, description="Article not found")
def approve_article(article_id: int) -> dict[str, object]:
    session = get_session()
    article = _get_active_article_for_update(session, article_id)
    changed = article.status == ArticleStatus.DRAFT
    if changed:
        article.status = ArticleStatus.APPROVED
        session.add(
            OutboxEvent(
                event_type="article.approved",
                payload={"articleId": article.id, "status": article.status.value},
            )
        )
    result = _moderation_response(article)
    session.commit()
    if changed:
        logger.info("article_approved", extra={"article_id": article_id})
    return result
