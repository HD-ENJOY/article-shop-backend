from datetime import UTC, datetime, timedelta

import jwt
from pydantic import SecretStr

JWT_ALGORITHM = "HS256"


def create_access_token(
    user_id: int,
    secret_key: SecretStr,
    token_version: int = 0,
) -> str:
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(UTC) + timedelta(minutes=30),
        "token_version": token_version,
    }
    return jwt.encode(payload, secret_key.get_secret_value(), algorithm=JWT_ALGORITHM)


def read_access_token(token: str, secret_key: SecretStr) -> tuple[int, int]:
    # Verify the signature and expiration using the configured algorithm and key.
    payload = jwt.decode(
        token,
        secret_key.get_secret_value(),
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "exp", "token_version"]},
    )

    token_version = payload["token_version"]

    if type(token_version) is not int or token_version < 0:
        raise jwt.InvalidTokenError("Invalid token version")

    # The subject is encoded as a string, but the database user ID is an integer.
    return int(payload["sub"]), token_version
