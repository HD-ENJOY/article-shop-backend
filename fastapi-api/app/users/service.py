from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.users.models import User
from app.users.passwords import hash_password
from app.users.schemas import RegisterRequest

from app.users.passwords import hash_password, verify_password
from app.users.schemas import LoginRequest, RegisterRequest

_dummy_password_hash = hash_password("dummy-password-for-login")


class UsernameTakenError(Exception):
    pass


def register_user(session: Session, request: RegisterRequest) -> int:
    user = User(
        user_name=request.user_name,
        password_hash=hash_password(request.password.get_secret_value()),
    )
    session.add(user)

    try:
        session.flush()
        user_id = user.id
        session.commit()
    except IntegrityError as error:
        session.rollback()

        if (
                isinstance(error.orig, UniqueViolation)
                and error.orig.diag.constraint_name == "users_user_name_key"
        ):
            raise UsernameTakenError from error

        raise

    return user_id


def authenticate_user(session: Session, request: LoginRequest) -> int | None:
    statement = select(User).where(User.user_name == request.user_name, User.is_deleted.is_(False))
    user = session.scalar(statement)

    stored_hash = user.password_hash if user is not None else _dummy_password_hash
    password_matches = verify_password(request.password.get_secret_value(), stored_hash)

    if user is None or not password_matches:
        return None

    return user.id
