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


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_name: str = Field(alias="username", min_length=1, max_length=50)
    password: SecretStr = Field(min_length=1)


class ProfileResponse(BaseModel):
    id: int
    userName: str
    firstName: str | None
    lastName: str | None
    role: int
    amount: float


class UpdateProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: PersonName | None = Field(default=None, alias="firstName")
    last_name: PersonName | None = Field(default=None, alias="lastName")


class UpdateUserRoleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Role


class AdminUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_name: str = Field(serialization_alias="userName")
    role: Role


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_password: SecretStr = Field(alias="newPassword", min_length=8, max_length=100)
