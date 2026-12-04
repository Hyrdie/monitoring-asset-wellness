from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

from .config import settings


class Base(DeclarativeBase):
    pass


# Serverless instances are short-lived and Supabase's pooler does the pooling, so keep no local pool.
# prepare_threshold=None disables prepared statements, which the transaction pooler does not support.
engine = create_engine(settings.database_url or "postgresql+psycopg://", poolclass=NullPool,
                       connect_args={"prepare_threshold": None, "connect_timeout": 10})
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as session:
        yield session
