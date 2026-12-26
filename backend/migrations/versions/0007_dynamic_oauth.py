"""Store registry connection identity and encrypted dynamic OAuth clients."""

import sqlalchemy as sa
from alembic import op

revision = "0007_dynamic_oauth"
down_revision = "0006_mcp_marketplace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tool_connections", sa.Column("registry_name", sa.String(200)))
    op.add_column("tool_connections", sa.Column("registry_version", sa.String(100)))
    op.add_column("tool_connections", sa.Column("remote_url", sa.Text()))
    op.add_column("tool_connections", sa.Column("oauth_client_ciphertext", sa.Text()))


def downgrade() -> None:
    # Dynamic connections cannot be represented without their endpoint and client.
    count = (
        op.get_bind()
        .execute(sa.text("SELECT COUNT(*) FROM tool_connections WHERE registry_name IS NOT NULL"))
        .scalar_one()
    )
    if count:
        raise RuntimeError("Remove registry-backed connections before downgrading")
    op.drop_column("tool_connections", "oauth_client_ciphertext")
    op.drop_column("tool_connections", "remote_url")
    op.drop_column("tool_connections", "registry_version")
    op.drop_column("tool_connections", "registry_name")
