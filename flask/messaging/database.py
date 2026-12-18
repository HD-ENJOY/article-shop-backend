from functools import cache

from settings import DatabaseSettings
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


@cache
def get_session_factory() -> sessionmaker[Session]:
    settings = DatabaseSettings()

    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
    )

    return sessionmaker(bind=engine)
