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


def calculate_permissions(
    role: Role, overrides: dict[Permission, PermissionEffect]
) -> frozenset[Permission]:
    permissions = set(ROLE_PERMISSIONS[role])

    for permission, effect in overrides.items():
        match effect:
            case PermissionEffect.ALLOW:
                permissions.add(permission)
            case PermissionEffect.DENY:
                permissions.discard(permission)

    return frozenset(permissions)


def get_effective_permissions(user: User) -> frozenset[Permission]:
    return calculate_permissions(
        user.role, {rule.permission: rule.effect for rule in user.permission_overrides}
    )
