from typing import Annotated

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy import select
from starlette import status

from app.db import CurrentSession
from app.users.dependencies import CurrentUser
from app.users.models import User
from app.users.roles import Role
from app.users.schemas import AdminUserResponse, UpdateUserRoleRequest

router = APIRouter(prefix="/admin/users", tags=["admin users"])


async def require_admin(user: CurrentUser) -> User:
    if user.role != Role.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")

    return user


AdminUser = Annotated[User, Depends(require_admin)]


@router.patch("/{user_id}/role", response_model=AdminUserResponse)
async def update_user_role(user_id: int, data: UpdateUserRoleRequest, admin: AdminUser,
                           session: CurrentSession) -> AdminUserResponse:
    admin_id = admin.id

    if user_id == admin_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot change your own role")

    statement = (
        select(User)
        .where(
            User.id.in_((admin_id, user_id)),
            User.is_deleted.is_(False)
        )
        .order_by(User.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    users_by_id = {
        user.id: user for user in await session.scalars(statement)
    }

    current_admin = users_by_id.get(admin_id)
    if current_admin is None or current_admin.role != Role.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )

    target = users_by_id.get(user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User does not exist")

    target.role = data.role
    await session.commit()
    return AdminUserResponse.model_validate(target)


@router.get(
    "",
    response_model=list[AdminUserResponse],
    dependencies=[Depends(require_admin)]
)
async def list_users(
        session: CurrentSession,
        q: Annotated[str | None, Query(min_length=1, max_length=50)] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0
) -> list[AdminUserResponse]:
    statement = select(
        User.id,
        User.user_name,
        User.role,
    ).where(User.is_deleted.is_(False))

    if q is not None:
        statement = statement.where(
            User.user_name.icontains(q, autoescape=True)
        )

    statement = statement.order_by(User.id).limit(limit).offset(offset)
    rows = (await session.execute(statement)).mappings()

    return [AdminUserResponse.model_validate(row) for row in rows]
