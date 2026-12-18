import logging
from collections.abc import Callable

from db import get_session
from flask.typing import ResponseReturnValue
from flask_smorest import Blueprint
from models import User
from sqlalchemy import update

from flask import g, jsonify
from users.dependencies import auth_docs, load_current_user
from users.passwords import hash_password, verify_password
from users.schemas import (
    ChangePasswordRequestSchema,
    ProfileResponseSchema,
    UpdateProfileRequestSchema,
)

logger = logging.getLogger(__name__)
users_bp = Blueprint("users", __name__, url_prefix="/users")

users_bp.before_request(load_current_user)


def profile_response(func: Callable[..., User]) -> Callable[..., ResponseReturnValue]:
    return users_bp.response(200, ProfileResponseSchema)(func)


@users_bp.get("/me")
@auth_docs()
@profile_response
def get_me() -> User:
    return g.current_user


@users_bp.patch("/me")
@auth_docs()
@users_bp.arguments(UpdateProfileRequestSchema, location="json")
@profile_response
def update_me(changes: dict[str, str | None]) -> User:
    user: User = g.current_user
    session = get_session()

    if changes:
        for field, value in changes.items():
            setattr(user, field, value)

        session.commit()
        logger.info("profile_updated")
        session.refresh(user)

    return user


@users_bp.put("/me/password")
@auth_docs()
@users_bp.arguments(ChangePasswordRequestSchema, location="json")
@users_bp.response(204)
@users_bp.alt_response(409, description="Account state changed")
@users_bp.alt_response(403, description="Incorrect current password")
def change_password(data: dict[str, str]) -> ResponseReturnValue:
    user: User = g.current_user
    session = get_session()

    password_matches = verify_password(
        data["current_password"],
        user.password_hash,
    )

    if not password_matches:
        return jsonify(detail="Incorrect current password"), 403

    new_hash = hash_password(data["new_password"])
    statement = (
        update(User)
        .where(
            User.id == user.id,
            User.token_version == user.token_version,
            User.is_deleted.is_(False),
        )
        .values(
            password_hash=new_hash,
            token_version=User.token_version + 1,
        )
        .returning(User.id)
    )

    updated_user_id = session.scalar(statement)

    if updated_user_id is None:
        session.rollback()
        return jsonify(detail="Account state changed. Please sign in again."), 409

    session.commit()
    logger.info("password_changed")

    return "", 204
