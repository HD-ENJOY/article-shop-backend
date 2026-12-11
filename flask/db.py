from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session, sessionmaker

from flask import Flask, current_app, g


def init_db(app: Flask, database_url: URL) -> None:
    engine = create_engine(database_url)
    app.extensions["sqlalchemy_engine"] = engine

    app.extensions["sqlalchemy_session_factory"] = sessionmaker(bind=engine)

    app.teardown_appcontext(close_session)


def get_session() -> Session:
    session = g.get("sqlalchemy_session")

    if session is None:
        session_factory = current_app.extensions["sqlalchemy_session_factory"]
        session = session_factory()
        g.sqlalchemy_session = session

    return session


def close_session(_error: BaseException | None) -> None:
    session = g.pop("sqlalchemy_session", None)

    if session is not None:
        session.close()
