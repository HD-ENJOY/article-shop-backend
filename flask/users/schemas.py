from marshmallow import Schema, fields, validate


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
