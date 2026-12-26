"""Add encrypted OAuth grants and short-lived authorization attempts."""

import sqlalchemy as sa
from alembic import op

revision = "0005_oauth"
down_revision = "0004_tools"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tool_connections",
        sa.Column("auth_type", sa.String(20), nullable=False, server_default="none"),
    )
    op.add_column("tool_connections", sa.Column("oauth_status", sa.String(20)))
    op.add_column("tool_connections", sa.Column("oauth_generation", sa.String(64)))
    op.execute("UPDATE tool_connections SET auth_type = 'token' WHERE ciphertext IS NOT NULL")
    op.create_table(
        "oauth_grants",
        sa.Column(
            "connection_id", sa.String(36),
            sa.ForeignKey("tool_connections.id", ondelete="CASCADE"), primary_key=True,
        ),
        sa.Column("config_fingerprint", sa.String(64), nullable=False),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "oauth_attempts",
        sa.Column("state_hash", sa.String(64), primary_key=True),
        sa.Column(
            "connection_id", sa.String(36),
            sa.ForeignKey("tool_connections.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("browser_hash", sa.String(64), nullable=False),
        sa.Column("verifier_ciphertext", sa.Text(), nullable=False),
        sa.Column("config_fingerprint", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_oauth_attempts_connection_id", "oauth_attempts", ["connection_id"])


def downgrade() -> None:
    op.drop_index("ix_oauth_attempts_connection_id", table_name="oauth_attempts")
    op.drop_table("oauth_attempts")
    op.drop_table("oauth_grants")
    # OAuth tokens cannot be represented by the previous schema.
    op.execute("UPDATE tool_connections SET tools = '[]' WHERE auth_type = 'oauth'")
    op.drop_column("tool_connections", "oauth_generation")
    op.drop_column("tool_connections", "oauth_status")
    op.drop_column("tool_connections", "auth_type")
