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
