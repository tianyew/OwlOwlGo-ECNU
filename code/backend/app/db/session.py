"""PostgreSQL connection factory for RAG and read-only legacy imports."""

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url


def database_engine(url: str) -> Engine:
    parsed = make_url(url)
    if parsed.drivername not in {"postgresql", "postgresql+psycopg"}:
        raise ValueError("DATABASE_URL must use postgresql+psycopg://")
    return create_engine(
        parsed.set(drivername="postgresql+psycopg"), pool_pre_ping=True,
        hide_parameters=True, connect_args={"connect_timeout": 5},
    )

