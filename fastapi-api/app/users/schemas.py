from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from app.users.roles import Role

PersonName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_name: Annotated[
        str,
        StringConstraints(min_length=3,
                          max_length=50,
                          pattern=r"^[A-Za-z0-9_.-]+$"),
    ] = Field(alias="userName")
    password: SecretStr = Field(min_length=8)


class AuthResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    accessToken: str
