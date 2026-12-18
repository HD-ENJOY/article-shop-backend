from app_logging import init_logging
from articles.article_routes import articles_bp, moderation_bp
from db import init_db
from flask_smorest import Api
from messaging.notification_routes import notifications_bp
from redis_client import init_redis
from settings import Settings
from users.admin_routes import admin_bp
from users.auth_routes import auth_bp
from users.profile_routes import users_bp

from flask import Flask


def create_app() -> Flask:
    settings = Settings()
    app = Flask(__name__)
    init_logging(app)

    app.config.update(
        APP_NAME=settings.app_name,
        API_TITLE=settings.app_name,
        API_VERSION="v1",
        OPENAPI_URL_PREFIX="/",
        OPENAPI_JSON_PATH="openapi.json",
        OPENAPI_SWAGGER_UI_PATH="/docs",
        OPENAPI_SWAGGER_UI_URL="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/",
        OPENAPI_VERSION="3.0.3",
        JWT_SECRET_KEY=settings.jwt_secret_key,
    )

    init_db(app, settings.database_url)
    init_redis(app, settings.redis_url)

    api = Api(app)

    api.spec.components.security_scheme(
        "bearerAuth",
        {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
    )

    api.register_blueprint(auth_bp)
    api.register_blueprint(users_bp)
    api.register_blueprint(admin_bp)
    api.register_blueprint(articles_bp)
    api.register_blueprint(moderation_bp)
    api.register_blueprint(notifications_bp)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
