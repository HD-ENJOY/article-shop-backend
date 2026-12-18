import logging
from decimal import Decimal

from flask import g, request, url_for
from flask.typing import ResponseReturnValue
from flask_smorest import Blueprint, abort
from marshmallow import RAISE, Schema, ValidationError, fields, pre_load, validate
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from db import get_session
from models import Article, ArticleStatus, Permission, User
from users.dependencies import load_current_user, require_permissions

logger = logging.getLogger(__name__)
articles_bp = Blueprint("articles", __name__, url_prefix="/articles")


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
                key: value.strip() if key in ("title", "excerpt") and isinstance(value, str) else value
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


class ArticleListQuerySchema(Schema):
    limit = fields.Integer(load_default=20, validate=validate.Range(min=1, max=100))
    offset = fields.Integer(load_default=0, validate=validate.Range(min=0))


@articles_bp.before_request
def authenticate_article_request() -> ResponseReturnValue | None:
    if request.endpoint == "articles.list_articles":
        return None
    return load_current_user()


def _article_response(article: Article, author: User) -> dict[str, object]:
    full_name = " ".join(part for part in (author.first_name, author.last_name) if part)
    return {
        "id": article.id,
        "title": article.title,
        "excerpt": article.excerpt,
        "price": article.price,
        "published_at": article.published_at,
        "author_id": article.author_id,
        "author_name": full_name or author.user_name,
    }


def _get_owned_article(session: Session, article_id: int, user: User) -> Article:
    article = session.scalar(
        select(Article)
        .where(Article.id == article_id, Article.is_deleted.is_(False))
        .with_for_update()
    )
    if article is None:
        abort(404, message="Article not found")
    if article.author_id != user.id:
        abort(403, message="Only the author can modify this article")
    return article


@articles_bp.get("")
@articles_bp.arguments(ArticleListQuerySchema, location="query", as_kwargs=True)
@articles_bp.response(200, ArticleResponseSchema(many=True))
def list_articles(limit: int, offset: int) -> list[dict[str, object]]:
    articles = get_session().scalars(
        select(Article)
        .options(joinedload(Article.author))
        .where(Article.is_deleted.is_(False), Article.status == ArticleStatus.APPROVED)
        .order_by(Article.published_at.desc(), Article.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [_article_response(article, article.author) for article in articles]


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
    return _article_response(article, article.author)


@articles_bp.post("")
@require_permissions(Permission.CREATE_ARTICLES)
@articles_bp.arguments(ArticleRequestSchema, as_kwargs=True)
@articles_bp.response(201, ArticleResponseSchema, headers={"Location": {"schema": {"type": "string"}}})
def create_article(title: str, excerpt: str, price: Decimal) -> tuple[dict[str, object], int, dict[str, str]]:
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
def update_article(article_id: int, title: str, excerpt: str, price: Decimal) -> dict[str, object]:
    user: User = g.current_user
    session = get_session()
    article = _get_owned_article(session, article_id, user)
    changed = (article.title, article.excerpt, article.price) != (title, excerpt, price)
    if changed:
        article.title, article.excerpt, article.price = title, excerpt, price
        article.status = ArticleStatus.DRAFT
    result = _article_response(article, user)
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
