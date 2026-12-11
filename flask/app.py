from db import init_db
from settings import Settings

from flask import Flask


def create_app() -> Flask:
    settings = Settings()
    app = Flask(__name__)
    app.config["APP_NAME"] = settings.app_name

    init_db(app, settings.database_url)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
