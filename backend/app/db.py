from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_config


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_config().database_url, pool_pre_ping=True)


def get_db() -> Iterator[Session]:
    """Request-scoped session. Routes commit explicitly; anything uncommitted is rolled back."""
    with Session(get_engine(), expire_on_commit=False) as session:
        yield session
