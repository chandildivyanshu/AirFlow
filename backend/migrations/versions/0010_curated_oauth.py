"""Preserve the identity of curated hosted MCP connections."""

import sqlalchemy as sa
from alembic import op

revision = "0010_curated_oauth"
down_revision = "0009_official_directory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tool_connections", sa.Column("curated_key", sa.String(80)))


def downgrade() -> None:
    count = (
        op.get_bind()
        .execute(sa.text("SELECT COUNT(*) FROM tool_connections WHERE curated_key IS NOT NULL"))
        .scalar_one()
    )
    if count:
        raise RuntimeError("Remove curated connections before downgrading")
    op.drop_column("tool_connections", "curated_key")
