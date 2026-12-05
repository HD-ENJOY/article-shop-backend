from typing import Annotated

from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy import select

from app.db import CurrentSession
from app.users.models import User
from app.users.tokens import read_access_token_user_id

bearer = HTTPBearer(bearerFormat="JWT")


async def get_current_user(
        credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
        session: CurrentSession
) -> User:
    try:
        user_id = read_access_token_user_id(credentials.credentials)
    except (InvalidTokenError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error

    user = await session.scalar(
        select(User).where(
            User.id == user_id,
            User.is_deleted.is_(False),
        )
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]

optional_bearer = HTTPBearer(
    bearerFormat="JWT",
    scheme_name=bearer.scheme_name,
    auto_error=False,
)


async def get_optional_user(
        request: Request,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None,
            Depends(optional_bearer)
        ],
        session: CurrentSession
) -> User | None:
    if credentials is None:
        if "authorization" in request.headers:
            raise bearer.make_not_authenticated_error()
        return None

    return await get_current_user(credentials, session)


OptionalCurrentUser = Annotated[User | None, Depends(get_optional_user)]
