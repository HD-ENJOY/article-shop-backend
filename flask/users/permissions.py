from models import Permission, PermissionEffect, Role, User

USER_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.READ_ARTICLES,
        Permission.EDIT_OWN_ARTICLES,
        Permission.DELETE_OWN_ARTICLES,
        Permission.LIKE_ARTICLES,
    }
)


WRITER_PERMISSIONS: frozenset[Permission] = USER_PERMISSIONS | {
    Permission.CREATE_ARTICLES
}


APPROVER_PERMISSIONS: frozenset[Permission] = USER_PERMISSIONS | {
    Permission.MODERATE_ARTICLES,
    Permission.APPROVE_ARTICLES,
}

ADMIN_PERMISSIONS: frozenset[Permission] = APPROVER_PERMISSIONS | {
    Permission.VIEW_USERS,
    Permission.MANAGE_ROLES,
    Permission.MANAGE_PERMISSIONS,
}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.USER: USER_PERMISSIONS,
    Role.WRITER: WRITER_PERMISSIONS,
    Role.APPROVER: APPROVER_PERMISSIONS,
    Role.ADMIN: ADMIN_PERMISSIONS,
}


def get_effective_permissions(user: User) -> frozenset[Permission]:
    permissions = set(ROLE_PERMISSIONS[user.role])

    for override in user.permission_overrides:
        match override.effect:
            case PermissionEffect.ALLOW:
                permissions.add(override.permission)
            case PermissionEffect.DENY:
                permissions.discard(override.permission)

    return frozenset(permissions)
