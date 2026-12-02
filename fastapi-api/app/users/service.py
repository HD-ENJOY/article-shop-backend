from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.users.models import User
from app.users.passwords import hash_password
from app.users.schemas import RegisterRequest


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
