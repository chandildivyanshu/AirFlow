"""Persist workflow drafts, layout and immutable published versions."""

import sqlalchemy as sa
from alembic import op

revision = "0003_workflow_versions"
down_revision = "0002_providers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("workflows", sa.Column("draft_definition", sa.JSON()))
    op.add_column("workflows", sa.Column("layout", sa.JSON()))
    op.add_column(
        "workflows",
        sa.Column("published_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_table(
        "workflow_versions",
        sa.Column("workflow_id", sa.String(36), sa.ForeignKey("workflows.id"), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute(
        "INSERT INTO workflow_versions (workflow_id, version, name, definition, created_at) "
        "SELECT id, 1, name, definition, created_at FROM workflows"
    )


def downgrade() -> None:
    # Restore definitions understood by the previous app. Run snapshots remain immutable.
    op.execute(
        "UPDATE workflows SET definition = ("
        "SELECT definition FROM workflow_versions "
        "WHERE workflow_id = workflows.id AND version = 1"
        ")"
    )
    op.drop_table("workflow_versions")
    op.drop_column("workflows", "published_version")
    op.drop_column("workflows", "layout")
    op.drop_column("workflows", "draft_definition")
