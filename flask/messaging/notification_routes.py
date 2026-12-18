import json
import logging
from uuid import UUID

from db import get_session
from flask import Response, current_app, g, request
from flask_smorest import Blueprint, abort
from jwt import InvalidTokenError
from marshmallow import Schema, fields, validate
from models import Article, ArticleApprovalNotice, User
from redis import RedisError
from redis_client import HEARTBEAT_SECONDS, notice_channel
from sqlalchemy import select
from users.dependencies import auth_docs, load_current_user
from users.tokens import read_access_token

logger = logging.getLogger(__name__)
notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")
notifications_bp.before_request(load_current_user)


class NoticeSchema(Schema):
    event_id = fields.UUID(data_key="eventId")
    article_id = fields.Integer(data_key="articleId")
    recorded_at = fields.DateTime(data_key="recordedAt")


class HistoryQuery(Schema):
    limit = fields.Integer(load_default=20, validate=validate.Range(min=1, max=100))
    offset = fields.Integer(load_default=0, validate=validate.Range(min=0))


def author_notices(author_id: int):
    return (
        select(ArticleApprovalNotice)
        .join(Article, Article.id == ArticleApprovalNotice.article_id)
        .where(Article.author_id == author_id)
    )


@notifications_bp.get("")
@auth_docs()
@notifications_bp.arguments(HistoryQuery, location="query", as_kwargs=True)
@notifications_bp.response(200, NoticeSchema(many=True))
def history(limit: int, offset: int):
    statement = author_notices(g.current_user.id).order_by(
        ArticleApprovalNotice.recorded_at.desc(), ArticleApprovalNotice.event_id.desc()
    )
    return list(get_session().scalars(statement.limit(limit).offset(offset)))


@notifications_bp.get("/stream")
@auth_docs()
@notifications_bp.doc(responses={
    "200": {"description": "Live article.approved events",
            "content": {"text/event-stream": {"schema": {"type": "string"}}}},
    "503": {"description": "Redis unavailable"},
})
def stream_notifications() -> Response:
    client = current_app.extensions.get("notification_redis")
    if client is None:
        abort(503, message="Redis unavailable")
    author_id = g.current_user.id
    credentials = request.authorization
    if credentials is None or not credentials.token:
        abort(401, message="Not authenticated")
    token = credentials.token
    secret = current_app.config["JWT_SECRET_KEY"]
    factory = current_app.extensions["sqlalchemy_session_factory"]
    subscription = client.pubsub()
    try:
        subscription.subscribe(notice_channel(author_id))
        ack = subscription.get_message(timeout=2)
        if not ack or ack["type"] != "subscribe":
            raise RedisError("Subscription not confirmed")
    except RedisError:
        subscription.close()
        abort(503, message="Redis unavailable")

    def generate():
        schema = NoticeSchema()
        try:
            yield ": connected\n\n"
            while True:
                message = subscription.get_message(timeout=HEARTBEAT_SECONDS)
                _, version = read_access_token(token, secret)
                # Release the DB connection before waiting for the next event.
                with factory() as session:
                    active_version = session.scalar(
                        select(User.token_version).where(
                            User.id == author_id, User.is_deleted.is_(False)
                        )
                    )
                    if active_version != version:
                        return
                    if message and message["type"] == "message":
                        event_id = UUID(message["data"])
                        notice = session.scalar(author_notices(author_id).where(
                            ArticleApprovalNotice.event_id == event_id
                        ))
                        if notice is None:
                            continue
                        data = json.dumps(schema.dump(notice))
                        frame = f"id: {event_id}\nevent: article.approved\ndata: {data}\n\n"
                    else:
                        frame = ": heartbeat\n\n"
                yield frame
        except InvalidTokenError:
            return
        except RedisError:
            logger.warning("Redis notification stream disconnected")
        finally:
            subscription.close()

    response = Response(generate(), mimetype="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
    })
    response.call_on_close(subscription.close)
    return response
