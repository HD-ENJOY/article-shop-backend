from marshmallow import (
    RAISE,
    Schema,
    ValidationError,
    fields,
    pre_load,
    validate,
    validates_schema,
)
from models import Permission, Role, User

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
                "enum": [permission.value for permission in Permission],
            },
        },
    )

    @staticmethod
    def get_role(user: User) -> int:
        return ROLE_NUMBERS[user.role]

    @staticmethod
    def get_permissions(user: User) -> list[str]:
        return sorted(
            permission.value for permission in get_effective_permissions(user)
        )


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


class UserPermissionsResponseSchema(Schema):
    user_id = fields.Integer(required=True, data_key="userId")
    role = fields.Enum(Role, required=True, by_value=True)
    role_permissions = fields.List(
        fields.Enum(
            Permission,
            by_value=True,
        ),
        required=True,
        data_key="rolePermissions",
    )
    allowed_permissions = fields.List(
        fields.Enum(
            Permission,
            by_value=True,
        ),
        data_key="allowedPermissions",
        required=True,
    )
    denied_permissions = fields.List(
        fields.Enum(
            Permission,
            by_value=True,
        ),
        data_key="deniedPermissions",
        required=True,
    )
    effective_permissions = fields.List(
        fields.Enum(
            Permission,
            by_value=True,
        ),
        required=True,
        data_key="effectivePermissions",
    )


class AdminUserResponseSchema(Schema):
    id = fields.Integer(required=True)
    user_name = fields.String(data_key="userName", required=True)
    role = fields.Enum(Role, required=True, by_value=True)


class ListUsersQuerySchema(Schema):
    q = fields.String(
        allow_none=True, load_default=None, validate=validate.Length(min=1, max=50)
    )
    limit = fields.Integer(load_default=20, validate=validate.Range(min=1, max=100))
    offset = fields.Integer(load_default=0, validate=validate.Range(min=0))


class UpdateUserRoleRequestSchema(Schema):
    class Meta:
        unknown = RAISE

    role = fields.Enum(Role, required=True, by_value=True)


class PermissionsResponseSchema(Schema):
    permissions = fields.List(
        fields.Enum(
            Permission,
            by_value=True,
        ),
        required=True,
    )


class UpdateUserPermissionsRequestSchema(Schema):
    class Meta:
        unknown = RAISE

    allowed_permissions = fields.List(
        fields.Enum(
            Permission,
            by_value=True,
        ),
        required=True,
        data_key="allowedPermissions",
    )

    denied_permissions = fields.List(
        fields.Enum(
            Permission,
            by_value=True,
        ),
        required=True,
        data_key="deniedPermissions",
    )

    @validates_schema
    def validate_permissions(self, data, **kwargs):
        allowed = data["allowed_permissions"]
        denied = data["denied_permissions"]

        field_name = None
        if len(allowed) != len(set(allowed)):
            field_name = "allowed_permissions"
        elif len(denied) != len(set(denied)):
            field_name = "denied_permissions"

        if field_name:
            raise ValidationError(
                "Permissions should not have duplicates",
                field_name=field_name,
            )

        if set(allowed) & set(denied):
            raise ValidationError("Permissions should exist only in allowed or denied")
