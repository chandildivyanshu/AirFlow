"""Store the shared public Composio toolkit catalog snapshot."""

import sqlalchemy as sa
from alembic import op

revision = "0012_toolkit_catalog_cache"
down_revision = "0011_composio_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "toolkit_catalog_cache",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("refreshed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retry_after", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("toolkit_catalog_cache")
