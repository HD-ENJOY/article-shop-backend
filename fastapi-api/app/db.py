from sqlalchemy import URL, create_engine
from sqlalchemy.orm import DeclarativeBase, Session

from typing import Annotated

from fastapi import Depends

from collections.abc import Iterator

from app.settings import Settings


class Base(DeclarativeBase):
    pass


def get_database_url() -> URL:
    settings = Settings()

    return URL.create(
        "postgresql+psycopg",
        username=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )


engine = create_engine(get_database_url())


def get_db() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


CurrentSession = Annotated[Session, Depends(get_db)]
