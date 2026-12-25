"""Add provider selection and encrypted workspace credentials."""

import sqlalchemy as sa
from alembic import op

revision = "0002_providers"
down_revision = "0001_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("provider", sa.String(40), nullable=True))
    # Only the previously supported live model has an unambiguous provider.
    op.execute("UPDATE agents SET provider = 'deepseek' WHERE model = 'deepseek-flash'")
    op.create_table(
        "provider_credentials",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "provider"),
    )
    op.create_index(
        "ix_provider_credentials_workspace_id", "provider_credentials", ["workspace_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_provider_credentials_workspace_id", table_name="provider_credentials")
    op.drop_table("provider_credentials")
    op.drop_column("agents", "provider")
