
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool
from .config import settings


def normalize_database_url(database_url: str) -> str:
    """Normalize hosted PostgreSQL URLs for SQLAlchemy and psycopg 3."""
    if database_url.startswith("postgres://"):
        return "postgresql+psycopg://" + database_url[len("postgres://"):]
    if database_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + database_url[len("postgresql://"):]
    return database_url


def create_database_engine(database_url: str):
    normalized_url = normalize_database_url(database_url)
    if normalized_url.startswith("sqlite"):
        return create_engine(
            normalized_url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )
    if normalized_url.startswith("postgresql"):
        return create_engine(
            normalized_url,
            poolclass=NullPool,
            pool_pre_ping=True,
        )
    return create_engine(normalized_url, pool_pre_ping=True)


normalized_database_url = normalize_database_url(settings.database_url)
engine = create_database_engine(normalized_database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
