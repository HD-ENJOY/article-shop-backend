from collections.abc import Callable, Sequence

from db import get_session
from flask.typing import ResponseReturnValue
from flask_smorest import Blueprint, abort
from models import Permission, PermissionEffect, Role, User
from sqlalchemy import RowMapping, select
from sqlalchemy.orm import load_only, selectinload
from sqlalchemy.util import memoized_instancemethod

from flask import g, jsonify
from users.dependencies import load_current_user, require_permissions
from users.permissions import ROLE_PERMISSIONS, get_effective_permissions
from users.schemas import (
    AdminUserResponseSchema,
    ListUsersQuerySchema,
    PermissionsResponseSchema,
    UpdateUserRoleRequestSchema,
    UserPermissionsResponseSchema,
)

admin_bp = Blueprint(
    "admin",
    __name__,
    url_prefix="/admin",
)

admin_bp.before_request(load_current_user)


def admin_many_response(
    func: Callable[..., Sequence[RowMapping]],
) -> Callable[..., ResponseReturnValue]:
    return admin_bp.response(200, AdminUserResponseSchema(many=True))(func)


def admin_response(
    func: Callable[..., User],
) -> Callable[..., ResponseReturnValue]:
    return admin_bp.response(200, AdminUserResponseSchema)(func)


@admin_bp.get("/users")
@require_permissions(Permission.VIEW_USERS)
@admin_bp.arguments(ListUsersQuerySchema, location="query", as_kwargs=True)
@admin_many_response
def list_users(q: str | None, limit: int, offset: int) -> Sequence[RowMapping]:
    statement = select(
        User.id,
        User.user_name,
        User.role,
    ).where(User.is_deleted.is_(False))

    if q is not None:
        statement = statement.where(User.user_name.icontains(q, autoescape=True))

    statement = statement.order_by(User.id).limit(limit).offset(offset)

    users = get_session().execute(statement).mappings().all()

    return users


@admin_bp.patch("/users/<int:user_id>/role")
@require_permissions(Permission.MANAGE_ROLES)
@admin_bp.arguments(UpdateUserRoleRequestSchema, location="json", as_kwargs=True)
@admin_bp.alt_response(404, description="User does not exist")
@admin_response
def update_user_role(user_id: int, role: Role) -> User:
    current_user: User = g.current_user

    if current_user.id == user_id:
        abort(403, message="You cannot change your own role")

    session = get_session()

    statement = (
        select(User)
        .where(
            User.id.in_([user_id, current_user.id]),
            User.is_deleted.is_(False),
        )
        .order_by(User.id)
        .options(
            load_only(User.id, User.user_name, User.role),
            selectinload(User.permission_overrides),
        )
        .execution_options(populate_existing=True)
        .with_for_update()
    )

    users_by_id = {user.id: user for user in session.scalars(statement)}

    current_admin = users_by_id.get(current_user.id)
    target = users_by_id.get(user_id)

    if current_admin is None:
        abort(403, message="Admin doesn't exist")

    if target is None:
        abort(404, message="User does not exist")

    admin_permissions = get_effective_permissions(current_admin)

    if Permission.MANAGE_ROLES not in admin_permissions:
        abort(403, message="MANAGE_ROLES is required")

    if current_admin.role != Role.ADMIN and (
        target.role == Role.ADMIN or role == Role.ADMIN
    ):
        abort(403, message="Only administrators can assign or modify the Admin role")

    target.role = role

    session.commit()

    return target


@admin_bp.get("/permissions")
@require_permissions(Permission.MANAGE_PERMISSIONS)
@admin_bp.response(200, PermissionsResponseSchema)
def get_permissions() -> dict[str, list[Permission]]:
    return {"permissions": sorted(Permission)}


@admin_bp.get("/users/<int:user_id>/permissions")
@require_permissions(Permission.MANAGE_PERMISSIONS)
@admin_bp.response(200, UserPermissionsResponseSchema)
@admin_bp.alt_response(404, description="User does not exist")
def get_user_permissions(user_id: int) -> dict[str, object]:
    user = get_session().scalar(
        select(User)
        .where(User.id == user_id, User.is_deleted.is_(False))
        .options(selectinload(User.permission_overrides))
    )

    if user is None:
        abort(404, message="User does not exist")

    allowed_permissions: list[Permission] = []
    denied_permissions: list[Permission] = []
    effective_permissions = get_effective_permissions(user)

    for permission_override in user.permission_overrides:
        match permission_override.effect:
            case PermissionEffect.ALLOW:
                allowed_permissions.append(permission_override.permission)
            case PermissionEffect.DENY:
                denied_permissions.append(permission_override.permission)

    result = {
        "user_id": user.id,
        "role": user.role,
        "role_permissions": sorted(ROLE_PERMISSIONS[user.role]),
        "allowed_permissions": sorted(allowed_permissions),
        "denied_permissions": sorted(denied_permissions),
        "effective_permissions": sorted(effective_permissions),
    }

    return result
