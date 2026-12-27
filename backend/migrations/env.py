"""Alembic entry point. The database URL comes from the application settings."""

from alembic import context

from app.core.config import get_settings
from app.database.session import build_engine
from app.models import Base

url = context.config.get_main_option("sqlalchemy.url") or get_settings().database_url

with build_engine(url).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
