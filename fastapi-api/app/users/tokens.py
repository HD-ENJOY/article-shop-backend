from datetime import UTC, datetime, timedelta

import jwt

from app.settings import Settings

settings = Settings()

JWT_ALGORITHM = "HS256"


def create_access_token(user_id: int) -> str:
    expires_at = datetime.now(UTC) + timedelta(minutes=30)
    payload = {
        "sub": str(user_id),
        "exp": expires_at
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=JWT_ALGORITHM
    )


def read_access_token_user_id(token: str) -> int:
    payload = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "exp"]},
    )
    return int(payload["sub"])
