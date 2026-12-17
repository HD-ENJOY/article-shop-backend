from flask import Response, current_app, jsonify
from flask_smorest import Blueprint
from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError

from db import get_session
from models import User
from users.passwords import hash_password
from users.schemas import RegisterRequestSchema, AuthResponseSchema, LoginRequestSchema
from users.service import authenticate_user
from users.tokens import create_access_token

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.post("/register")
@auth_bp.arguments(RegisterRequestSchema, location="json")
@auth_bp.response(200, AuthResponseSchema)
def register(data: dict[str, str]) -> dict[str, str] | tuple[Response, int]:
    password_hash = hash_password(data["password"])
    session = get_session()

    try:
        with session.begin():
            user = User(user_name=data["user_name"], password_hash=password_hash)
            session.add(user)

            session.flush()
            token = create_access_token(
                user_id=user.id,
                secret_key=current_app.config["JWT_SECRET_KEY"],
                token_version=user.token_version,
            )
    except IntegrityError as error:
        if (
                isinstance(error.orig, UniqueViolation)
                and error.orig.diag.constraint_name == "users_user_name_key"
        ):
            return jsonify(detail="Username is already taken"), 409

        raise

    return {"access_token": token}


@auth_bp.post("/login")
@auth_bp.arguments(LoginRequestSchema, location="json")
@auth_bp.response(200, AuthResponseSchema)
def login(data: dict[str, str]) -> dict[str, str] | tuple[Response, int]:
    user = authenticate_user(get_session(), data["user_name"], data["password"])

    if user is None:
        return jsonify(detail="Incorrect username or password"), 401

    token = create_access_token(
        user_id=user.id,
        secret_key=current_app.config["JWT_SECRET_KEY"],
        token_version=user.token_version,
    )

    return {"access_token": token}
