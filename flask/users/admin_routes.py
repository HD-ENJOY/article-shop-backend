import logging
from collections.abc import Callable, Sequence

from db import get_session
from flask.typing import ResponseReturnValue
from flask_smorest import Blueprint, abort
from models import Permission, PermissionEffect, Role, User, UserPermission
from sqlalchemy import RowMapping, select
from sqlalchemy.orm import Session, load_only, selectinload

from flask import g
from users.dependencies import load_current_user, require_permissions
from users.permissions import ROLE_PERMISSIONS, calculate_permissions, get_effective_permissions
from users.schemas import (
    AdminUserResponseSchema,
    ListUsersQuerySchema,
    PermissionsResponseSchema,
    UpdateUserPermissionsRequestSchema,
    UpdateUserRoleRequestSchema,
    UserPermissionsResponseSchema,
)

logger = logging.getLogger(__name__)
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


def _get_locked_users(session: Session, actor_id: int, user_id: int) -> tuple[User, User]:
    # Lock in the same order for role changes and permission changes.
    statement = (
        select(User)
        .where(
            User.id.in_([user_id, actor_id]),
            User.is_deleted.is_(False),
        )
        .order_by(User.id)
        .options(
            load_only(User.id, User.user_name, User.role, User.token_version),
            selectinload(User.permission_overrides),
        )
        .execution_options(populate_existing=True)
        .with_for_update()
    )

    users_by_id = {user.id: user for user in session.scalars(statement)}

    actor = users_by_id.get(actor_id)
    target = users_by_id.get(user_id)

    if actor is None:
        abort(403, message="Admin does not exist")
    if actor.token_version != g.token_version:
        abort(401, message="Invalid or expired access token", headers={"WWW-Authenticate": "Bearer"})
    if target is None:
        abort(404, message="User does not exist")

    return actor, target


def _check_delegation(
    actor_permissions: frozenset[Permission],
    target: User,
    role: Role,
    desired: dict[Permission, PermissionEffect],
) -> None:
    # Removing a DENY or changing the role can restore inherited permissions.
    added = calculate_permissions(role, desired) - get_effective_permissions(target)
    if not added.issubset(actor_permissions):
        abort(403, message="You can only grant permissions you have")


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

    current_admin, target = _get_locked_users(session, current_user.id, user_id)
    admin_permissions = get_effective_permissions(current_admin)

    if Permission.MANAGE_ROLES not in admin_permissions:
        abort(403, message="MANAGE_ROLES is required")

    if current_admin.role != Role.ADMIN:
        if target.role == Role.ADMIN or role == Role.ADMIN:
            abort(403, message="Only administrators can assign or modify the Admin role")
        overrides = {rule.permission: rule.effect for rule in target.permission_overrides}
        _check_delegation(admin_permissions, target, role, overrides)

    old_role = target.role
    target.role = role

    session.commit()
    if old_role != role:
        logger.info("role_changed", extra={"old_role": old_role, "new_role": role})

    return target


@admin_bp.get("/permissions")
@require_permissions(Permission.MANAGE_PERMISSIONS)
@admin_bp.response(200, PermissionsResponseSchema)
def get_permissions() -> dict[str, list[Permission]]:
    return {"permissions": sorted(Permission)}


def _permissions_response(user: User) -> dict[str, object]:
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

    return _permissions_response(user)


def _validate_permission_changes(
    admin: User,
    target: User,
    existing: dict[Permission, UserPermission],
    desired: dict[Permission, PermissionEffect],
) -> None:
    admin_permissions = get_effective_permissions(admin)
    if Permission.MANAGE_PERMISSIONS not in admin_permissions:
        abort(403, message="MANAGE_PERMISSIONS is required")

    if admin.role == Role.ADMIN:
        return

    if target.role == Role.ADMIN:
        abort(403, message="Only administrators can modify another administrator's permissions")

    for permission in (Permission.MANAGE_ROLES, Permission.MANAGE_PERMISSIONS):
        current = existing.get(permission)
        old_effect = current.effect if current is not None else None
        if old_effect != desired.get(permission):
            abort(403, message=f"Cannot modify protected permission: {permission.value}")

    _check_delegation(admin_permissions, target, target.role, desired)


def _replace_permission_overrides(
    session: Session,
    user_id: int,
    desired: dict[Permission, PermissionEffect],
) -> tuple[User, dict[Permission, PermissionEffect | None]]:
    actor_id = g.current_user.id
    if actor_id == user_id:
        abort(403, message="You cannot change your own permissions")

    admin, target = _get_locked_users(session, actor_id, user_id)
    existing = {rule.permission: rule for rule in target.permission_overrides}
    _validate_permission_changes(admin, target, existing, desired)

    to_remove = existing.keys() - desired.keys()
    to_add = desired.keys() - existing.keys()
    to_update = {
        p for p in existing.keys() & desired.keys() if existing[p].effect != desired[p]
    }

    for permission in to_remove:
        target.permission_overrides.remove(existing[permission])

    for permission in to_add:
        target.permission_overrides.append(
            UserPermission(
                permission=permission,
                effect=desired[permission],
            )
        )

    for permission in to_update:
        existing[permission].effect = desired[permission]

    changes = {p: desired.get(p) for p in sorted(to_add | to_update | to_remove)}
    return target, changes


@admin_bp.put("/users/<int:user_id>/permissions")
@require_permissions(Permission.MANAGE_PERMISSIONS)
@admin_bp.arguments(UpdateUserPermissionsRequestSchema, location="json")
@admin_bp.response(200, UserPermissionsResponseSchema)
@admin_bp.alt_response(404, description="User does not exist")
def update_user_permissions(
    data: dict[str, list[Permission]], user_id: int
) -> dict[str, object]:
    desired = {p: PermissionEffect.ALLOW for p in data["allowed_permissions"]}
    desired.update({p: PermissionEffect.DENY for p in data["denied_permissions"]})

    session = get_session()
    target, changes = _replace_permission_overrides(session, user_id, desired)
    result = _permissions_response(target)
    session.commit()
    if changes:
        logger.info("permissions_updated", extra={"changed_permissions": changes})
    return result


@admin_bp.delete("/users/<int:user_id>/permissions")
@require_permissions(Permission.MANAGE_PERMISSIONS)
@admin_bp.response(204)
@admin_bp.alt_response(404, description="User does not exist")
def delete_user_permissions(user_id: int) -> ResponseReturnValue:
    session = get_session()
    _, changes = _replace_permission_overrides(session, user_id, {})
    session.commit()
    if changes:
        logger.info("permissions_reset", extra={"changed_permissions": changes})
    return "", 204
