from datetime import UTC, datetime, timedelta

import jwt
from pydantic import SecretStr


JWT_ALGORITHM = "HS256"


def create_access_token(user_id: int, secret_key: SecretStr) -> str:
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(UTC) + timedelta(minutes=30),
    }
    return jwt.encode(payload, secret_key.get_secret_value(), algorithm=JWT_ALGORITHM)


def read_access_token_user_id(token: str, secret_key: SecretStr) -> int:
    # Verify the signature and expiration using the configured algorithm and key.
    payload = jwt.decode(
        token,
        secret_key.get_secret_value(),
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "exp"]},
    )
    # The subject is encoded as a string, but the database user ID is an integer.
    return int(payload["sub"])
