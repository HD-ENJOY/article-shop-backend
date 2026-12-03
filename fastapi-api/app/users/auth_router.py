from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import CurrentSession
from app.users.schemas import AuthResponse, RegisterRequest, LoginRequest
from app.users.service import UsernameTakenError, register_user, authenticate_user
from app.users.tokens import create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse)
async def register(request: RegisterRequest, session: CurrentSession) -> AuthResponse:
    try:
        user_id = await register_user(session, request)
    except UsernameTakenError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already taken",
        ) from error

    return AuthResponse(accessToken=create_access_token(user_id))


@router.post("/login", response_model=AuthResponse)
async def login(request: LoginRequest, session: CurrentSession) -> AuthResponse:
    user_id = await authenticate_user(session, request)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )

    return AuthResponse(accessToken=create_access_token(user_id))
