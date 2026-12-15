from flask import request, jsonify, current_app, g
from flask_smorest import Blueprint
from flask.typing import ResponseReturnValue
from jwt import InvalidTokenError
from sqlalchemy import select

from db import get_session
from models import User
from users.schemas import ProfileResponseSchema, UpdateProfileRequestSchema
from users.tokens import read_access_token_user_id

users_bp = Blueprint("users", __name__, url_prefix="/users")


@users_bp.before_request
def load_current_user() -> ResponseReturnValue | None:
    if request.method == "OPTIONS":
        return None

    credentials = request.authorization
    if credentials is None or credentials.type != "bearer" or not credentials.token:
        return jsonify(detail="Not authenticated"), 401, {"WWW-Authenticate": "Bearer"}

    try:
        user_id = read_access_token_user_id(
            credentials.token,
            current_app.config["JWT_SECRET_KEY"],
        )
    except (InvalidTokenError, ValueError):
        return (
            jsonify(detailed="Invalid or expired access token"),
            401,
            {"WWW-Authenticate": "Bearer"},
        )

    user = get_session().scalar(
        select(User).where(User.id == user_id, User.is_deleted.is_(False)),
    )

    if user is None:
        return jsonify(detailed="User not found"), 404

    g.current_user = user
    return None


@users_bp.get("/me")
@users_bp.doc(security=[{"bearerAuth": []}])
@users_bp.response(200, ProfileResponseSchema)
def get_me() -> User:
    return g.current_user


@users_bp.patch("/me")
@users_bp.doc(security=[{"bearerAuth": []}])
@users_bp.arguments(UpdateProfileRequestSchema, location="json")
@users_bp.response(200, ProfileResponseSchema)
def update_me(changes: dict[str, str | None]) -> User:
    user: User = g.current_user
    session = get_session()

    if changes:
        for field, value in changes.items():
            setattr(user, field, value)

        session.commit()
        session.refresh(user)

    return user
