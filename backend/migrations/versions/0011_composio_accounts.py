"""Add references to Composio-managed accounts without changing legacy data."""

import sqlalchemy as sa
from alembic import op

revision = "0011_composio_accounts"
down_revision = "0010_curated_oauth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tool_connections", sa.Column("composio_account_id", sa.String(160)))
    op.add_column("tool_connections", sa.Column("composio_status", sa.String(20)))
    op.create_index(
        "uq_tool_connections_composio_account_id",
        "tool_connections",
        ["composio_account_id"],
        unique=True,
    )


def downgrade() -> None:
    count = (
        op.get_bind()
        .execute(
            sa.text("SELECT COUNT(*) FROM tool_connections WHERE composio_account_id IS NOT NULL")
        )
        .scalar_one()
    )
    if count:
        raise RuntimeError("Disconnect Composio accounts before downgrading")
    op.drop_index("uq_tool_connections_composio_account_id", table_name="tool_connections")
    op.drop_column("tool_connections", "composio_status")
    op.drop_column("tool_connections", "composio_account_id")
