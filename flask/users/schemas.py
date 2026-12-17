from marshmallow import (
    RAISE,
    Schema,
    ValidationError,
    fields,
    pre_load,
    validate,
    validates_schema,
)
from models import Permission, User

from users.permissions import get_effective_permissions
from users.roles import ROLE_NUMBERS


class RegisterRequestSchema(Schema):
    user_name = fields.String(
        data_key="userName",
        required=True,
        validate=[
            validate.Length(min=3, max=50),
            validate.Regexp(r"^[A-Za-z0-9_.-]+(?![\s\S])"),
        ],
    )

    password = fields.String(
        required=True,
        load_only=True,
        validate=validate.Length(min=8),
    )


class AuthResponseSchema(Schema):
    access_token = fields.String(data_key="accessToken")


class LoginRequestSchema(Schema):
    user_name = fields.String(
        data_key="username",
        required=True,
        validate=validate.Length(min=1, max=50),
    )

    password = fields.String(
        required=True,
        load_only=True,
        validate=validate.Length(min=8),
    )


class ProfileResponseSchema(Schema):
    id = fields.Integer(required=True)
    user_name = fields.String(data_key="userName", required=True)
    first_name = fields.String(data_key="firstName", required=True, allow_none=True)
    last_name = fields.String(data_key="lastName", required=True, allow_none=True)
    role = fields.Method("get_role", metadata={"type": "integer"})
    amount = fields.Float(required=True)

    permissions = fields.Method(
        "get_permissions",
        dump_only=True,
        metadata={
            "type": "array",
            "items": {
                "type": "string",
                "enum": [permission.value for permission in Permission]
            }
        }
    )

    @staticmethod
    def get_role(user: User) -> int:
        return ROLE_NUMBERS[user.role]

    


class UpdateProfileRequestSchema(Schema):
    class Meta:
        unknown = RAISE

    first_name = fields.String(
        data_key="firstName",
        required=False,
        allow_none=True,
        validate=validate.Length(min=1, max=100),
    )

    last_name = fields.String(
        data_key="lastName",
        required=False,
        allow_none=True,
        validate=validate.Length(min=1, max=100),
    )

    @pre_load
    def strip_names(self, data, **kwargs):
        if not isinstance(data, dict):
            return data

        cleaned_data = data.copy()

        for field in ("firstName", "lastName"):
            value = cleaned_data.get(field)

            if isinstance(value, str):
                cleaned_data[field] = value.strip()

        return cleaned_data


class ChangePasswordRequestSchema(Schema):
    class Meta:
        unknown = RAISE

    current_password = fields.String(
        data_key="currentPassword",
        required=True,
        load_only=True,
        validate=validate.Length(min=1),
    )

    new_password = fields.String(
        data_key="newPassword",
        required=True,
        load_only=True,
        validate=validate.Length(min=8, max=100),
    )

    @validates_schema
    def validate_passwords(self, data, **kwargs):
        if data["current_password"] == data["new_password"]:
            raise ValidationError(
                "New password must differ from the current password.",
                field_name="new_password",
            )
