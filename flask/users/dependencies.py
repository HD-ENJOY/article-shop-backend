from functools import wraps

from db import get_session
from flask.typing import ResponseReturnValue
from flask_smorest import Blueprint
from jwt import InvalidTokenError
from models import Permission, Role, User
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from flask import current_app, g, jsonify, request
from users.permissions import get_effective_permissions
from users.tokens import read_access_token


def load_current_user() -> ResponseReturnValue | None:
    if request.method == "OPTIONS":
        return None

    credentials = request.authorization
    if credentials is None or credentials.type != "bearer" or not credentials.token:
        return jsonify(detail="Not authenticated"), 401, {"WWW-Authenticate": "Bearer"}

    try:
        user_id, token_version = read_access_token(
            credentials.token,
            current_app.config["JWT_SECRET_KEY"],
        )
    except (InvalidTokenError, ValueError):
        return (
            jsonify(detail="Invalid or expired access token"),
            401,
            {"WWW-Authenticate": "Bearer"},
        )

    user = get_session().scalar(
        select(User)
        .options(selectinload(User.permission_overrides))
        .where(
            User.id == user_id,
            User.is_deleted.is_(False),
        ),
    )

    if user is None:
        return jsonify(detail="User not found"), 404

    if user.token_version != token_version:
        return (
            jsonify(detail="Invalid or expired access token"),
            401,
            {"WWW-Authenticate": "Bearer"},
        )

    g.current_user = user
    g.actor_id = user.id
    g.token_version = token_version

    return None


def auth_docs(*, forbidden_description: str | None = None):
    responses = {
        "401": {
            "description": "Not authenticated or invalid token",
        },
    }

    if forbidden_description is not None:
        responses["403"] = {
            "description": forbidden_description,
        }

    return Blueprint.doc(
        security=[{"bearerAuth": []}],
        responses=responses,
    )


def require_roles(*expected_roles: Role):
    roles = ", ".join(role.value for role in expected_roles)
    forbidden_description = f"Requires one of the roles: {roles}"

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs) -> ResponseReturnValue:
            user: User | None = g.get("current_user")

            if user is None:
                return (
                    jsonify(detail="Not authenticated"),
                    401,
                    {"WWW-Authenticate": "Bearer"},
                )

            if user.role not in expected_roles:
                return jsonify(detail="Forbidden"), 403

            return func(*args, **kwargs)

        return auth_docs(
            forbidden_description=forbidden_description,
        )(wrapper)

    return decorator


def require_permissions(*expected_permissions: Permission, match_all: bool = True):
    if not expected_permissions:
        raise ValueError("At least one permission is required.")

    required_permissions = frozenset(expected_permissions)
    permissions = ", ".join(
        permission.value for permission in expected_permissions
    )

    if match_all:
        forbidden_description = f"Requires all permissions: {permissions}"
    else:
        forbidden_description = f"Requires any of the permissions: {permissions}"

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs) -> ResponseReturnValue:
            user: User | None = g.get("current_user")

            if user is None:
                return (
                    jsonify(detail="Not authenticated"),
                    401,
                    {"WWW-Authenticate": "Bearer"},
                )

            user_permissions = get_effective_permissions(user)

            if match_all:
                has_access = required_permissions.issubset(user_permissions)
            else:
                has_access = not required_permissions.isdisjoint(user_permissions)

            if not has_access:
                return jsonify(detail="Forbidden"), 403

            return func(*args, **kwargs)

        return auth_docs(forbidden_description=forbidden_description)(wrapper)

    return decorator
