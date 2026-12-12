from sqlalchemy import select
from sqlalchemy.orm import Session

from models import User
from users.passwords import hash_password, verify_password

_dummy_password_hash = hash_password("dummy-password-for-login")


def authenticate_user(session: Session, user_name: str, password: str) -> int | None:
    statement = select(User).where(
        User.user_name == user_name,
        User.is_deleted.is_(False),
    )

    user = session.scalar(statement)

    stored_hash = user.password_hash if user is not None else _dummy_password_hash
    password_matches = verify_password(password, stored_hash)

    if user is None or not password_matches:
        return None

    return user.id
