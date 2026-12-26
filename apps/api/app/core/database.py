from functools import cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


@cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=5,
        pool_timeout=5,
        max_overflow=10,
        connect_args={"connect_timeout": settings.database_connect_timeout},
    )


@cache
def get_session_factory() -> sessionmaker:
    return sessionmaker(get_engine(), expire_on_commit=False)
