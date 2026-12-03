from fastapi import APIRouter

from app.db import CurrentSession
from app.users.dependencies import CurrentUser
from app.users.roles import Role
from app.users.schemas import ProfileResponse
from app.users.models import User
from app.users.schemas import ProfileResponse, UpdateProfileRequest

router = APIRouter(prefix="/users", tags=["users"])

ROLE_NUMBERS = {
    Role.USER: 0,
    Role.WRITER: 1,
    Role.APPROVER: 2,
    Role.ADMIN: 3,
}


def _profile_response(user: User) -> ProfileResponse:
    return ProfileResponse(
        id=user.id,
        userName=user.user_name,
        firstName=user.first_name,
        lastName=user.last_name,
        role=ROLE_NUMBERS[user.role],
        amount=float(user.amount),
    )


@router.get("/me", response_model=ProfileResponse)
async def get_me(user: CurrentUser) -> ProfileResponse:
    return _profile_response(user)


@router.patch("/me", response_model=ProfileResponse)
async def update_me(request: UpdateProfileRequest, user: CurrentUser, session: CurrentSession) -> ProfileResponse:
    changes = request.model_dump(exclude_unset=True)

    if changes:
        for field, value in changes.items():
            setattr(user, field, value)

        await session.commit()
        await session.refresh(user)

    return _profile_response(user)
