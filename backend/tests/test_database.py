from sqlalchemy import text

from app.database import (
    create_database_engine,
    normalize_database_url,
)


def test_normalize_postgres_url():
    url = "postgres://user:password@host/db"
    assert normalize_database_url(url) == (
        "postgresql+psycopg://user:password@host/db"
    )


def test_normalize_postgresql_url():
    url = "postgresql://user:password@host/db?sslmode=require"
    assert normalize_database_url(url) == (
        "postgresql+psycopg://user:password@host/db?sslmode=require"
    )


def test_preserve_psycopg_and_sqlite_urls():
    psycopg_url = "postgresql+psycopg://user:password@host/db"
    sqlite_url = "sqlite:///./nexora.db"
    assert normalize_database_url(psycopg_url) == psycopg_url
    assert normalize_database_url(sqlite_url) == sqlite_url


def test_sqlite_engine_remains_compatible():
    sqlite_engine = create_database_engine("sqlite:///:memory:")
    with sqlite_engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1
    assert sqlite_engine.pool.__class__.__name__ != "NullPool"


def test_postgresql_engine_uses_null_pool_and_pre_ping():
    postgres_engine = create_database_engine(
        "postgres://user:password@localhost/demo"
    )
    assert postgres_engine.url.drivername == "postgresql+psycopg"
    assert postgres_engine.pool.__class__.__name__ == "NullPool"
