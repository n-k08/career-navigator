"""PostgreSQL semantic memory index; portable SQLite mode retains JSON vectors."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        op.execute("ALTER TABLE career_memory ADD COLUMN vector_embedding vector(384)")
        op.execute(
            "CREATE INDEX ix_memory_vector ON career_memory USING hnsw (vector_embedding vector_cosine_ops)"
        )


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP INDEX ix_memory_vector")
        op.execute("ALTER TABLE career_memory DROP COLUMN vector_embedding")
