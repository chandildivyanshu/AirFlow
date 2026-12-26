"""Add workspace MCP connections, tool grants, and playground history."""

import sqlalchemy as sa
from alembic import op

revision = "0004_tools"
down_revision = "0003_workflow_versions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "agents", sa.Column("tool_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'"))
    )
    op.add_column(
        "agents", sa.Column("tool_call_limit", sa.Integer(), nullable=False, server_default="5")
    )
    with op.batch_alter_table("tool_operations") as batch:
        batch.alter_column("tool", existing_type=sa.String(80), type_=sa.String(240))
    op.create_table(
        "tool_connections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("server_key", sa.String(80), nullable=False),
        sa.Column("server_fingerprint", sa.String(64), nullable=False),
        sa.Column("ciphertext", sa.Text(), nullable=True),
        sa.Column("tools", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_tool_connections_workspace_id", "tool_connections", ["workspace_id"])
    op.create_table(
        "tool_invocations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("tool_id", sa.String(240), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_tool_invocations_workspace_id", "tool_invocations", ["workspace_id"])


def downgrade() -> None:
    op.drop_index("ix_tool_invocations_workspace_id", table_name="tool_invocations")
    op.drop_table("tool_invocations")
    op.drop_index("ix_tool_connections_workspace_id", table_name="tool_connections")
    op.drop_table("tool_connections")
    with op.batch_alter_table("tool_operations") as batch:
        batch.alter_column("tool", existing_type=sa.String(240), type_=sa.String(80))
    op.drop_column("agents", "tool_call_limit")
    op.drop_column("agents", "tool_ids")
