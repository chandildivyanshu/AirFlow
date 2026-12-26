"""Add the read-only MCP registry catalog and synchronization checkpoint."""

import sqlalchemy as sa
from alembic import op

revision = "0006_mcp_marketplace"
down_revision = "0005_oauth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mcp_registry_servers",
        sa.Column("name", sa.String(200), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("version", sa.String(100), nullable=False),
        sa.Column("website_url", sa.Text(), nullable=True),
    )
    op.create_table(
        "mcp_registry_sync",
        sa.Column("source", sa.String(40), primary_key=True),
        sa.Column("cursor", sa.Text(), nullable=True),
        sa.Column("started_at", sa.String(40), nullable=True),
        sa.Column("synced_at", sa.String(40), nullable=True),
    )
    op.execute("INSERT INTO mcp_registry_sync (source) VALUES ('mcp-official')")


def downgrade() -> None:
    op.drop_table("mcp_registry_sync")
    op.drop_table("mcp_registry_servers")
