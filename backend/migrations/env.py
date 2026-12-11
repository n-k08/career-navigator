from alembic import context
from app.db import Base, engine
from app import models  # noqa: F401

target_metadata = Base.metadata
if context.is_offline_mode():
    raise RuntimeError("Run migrations with a database connection")
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=engine.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()
