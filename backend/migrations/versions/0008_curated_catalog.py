"""Replace the bulk registry cache with a small curated catalog."""

import sqlalchemy as sa
from alembic import op

revision = "0008_curated_catalog"
down_revision = "0007_dynamic_oauth"
branch_labels = None
depends_on = None

# Editorial starting points, without usage rankings. URLs identify vendor documentation.
# Registry names are included only where the official registry identifies the project.
CATALOG = [
    (
        "github",
        "GitHub",
        "Work with repositories, issues, and pull requests.",
        "https://github.com/github/github-mcp-server",
        None,
        None,
    ),
    (
        "notion",
        "Notion",
        "Search and work with pages and databases.",
        "https://developers.notion.com",
        None,
        None,
    ),
    (
        "slack",
        "Slack",
        "Search conversations and collaborate in Slack.",
        "https://api.slack.com",
        None,
        None,
    ),
    (
        "linear",
        "Linear",
        "Work with issues, projects, and team planning.",
        "https://linear.app/docs/mcp",
        "app.linear/linear",
        None,
    ),
    (
        "sentry",
        "Sentry",
        "Inspect application errors and performance issues.",
        "https://docs.sentry.io",
        None,
        None,
    ),
    (
        "stripe",
        "Stripe",
        "Explore payments and billing integration data.",
        "https://docs.stripe.com",
        None,
        None,
    ),
    (
        "supabase",
        "Supabase",
        "Inspect and manage Supabase projects.",
        "https://supabase.com/docs/guides/getting-started/mcp",
        "com.supabase/mcp",
        None,
    ),
    (
        "microsoft-learn",
        "Microsoft Learn",
        "Search Microsoft documentation and code samples.",
        "https://learn.microsoft.com",
        None,
        "microsoft-learn",
    ),
    (
        "atlassian",
        "Atlassian",
        "Work with Jira and Confluence content.",
        "https://www.atlassian.com",
        None,
        None,
    ),
    (
        "figma",
        "Figma",
        "Inspect design files and design context.",
        "https://developers.figma.com",
        None,
        None,
    ),
    (
        "cloudflare",
        "Cloudflare",
        "Explore Cloudflare developer services.",
        "https://developers.cloudflare.com",
        None,
        None,
    ),
    (
        "vercel",
        "Vercel",
        "Inspect projects and deployments on Vercel.",
        "https://vercel.com/docs",
        "com.vercel/vercel-mcp",
        None,
    ),
    (
        "firebase",
        "Firebase",
        "Work with Firebase projects and services.",
        "https://firebase.google.com/docs",
        None,
        None,
    ),
    (
        "mongodb",
        "MongoDB",
        "Inspect and query MongoDB databases.",
        "https://www.mongodb.com/docs",
        None,
        None,
    ),
    (
        "redis",
        "Redis",
        "Explore Redis data and database operations.",
        "https://redis.io/docs",
        None,
        None,
    ),
    (
        "context7",
        "Context7",
        "Retrieve current library documentation and examples.",
        "https://context7.com",
        "io.github.upstash/context7",
        None,
    ),
    (
        "tavily",
        "Tavily",
        "Search and extract information from the web.",
        "https://docs.tavily.com",
        None,
        None,
    ),
    (
        "brave",
        "Brave Search",
        "Search the web using Brave Search.",
        "https://brave.com/search/api",
        None,
        None,
    ),
    (
        "perplexity",
        "Perplexity",
        "Search and research with Perplexity.",
        "https://docs.perplexity.ai",
        None,
        None,
    ),
    (
        "hubspot",
        "HubSpot",
        "Work with CRM and marketing records.",
        "https://developers.hubspot.com",
        None,
        None,
    ),
    (
        "salesforce",
        "Salesforce",
        "Explore Salesforce CRM data and metadata.",
        "https://developer.salesforce.com",
        None,
        None,
    ),
    (
        "asana",
        "Asana",
        "Search tasks, projects, and work tracking.",
        "https://developers.asana.com",
        None,
        None,
    ),
    (
        "gitlab",
        "GitLab",
        "Work with repositories and merge requests.",
        "https://docs.gitlab.com",
        None,
        None,
    ),
    (
        "datadog",
        "Datadog",
        "Inspect monitoring and observability data.",
        "https://docs.datadoghq.com",
        None,
        None,
    ),
    (
        "grafana",
        "Grafana",
        "Explore dashboards, metrics, and logs.",
        "https://grafana.com/docs",
        None,
        None,
    ),
]


def upgrade() -> None:
    # These tables contain public search cache metadata only. Connections live elsewhere.
    op.drop_table("mcp_registry_sync")
    op.drop_table("mcp_registry_servers")
    table = op.create_table(
        "mcp_curated_servers",
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("website_url", sa.Text(), nullable=True),
        sa.Column("registry_name", sa.String(200), nullable=True),
        sa.Column("trusted_key", sa.String(80), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.bulk_insert(
        table,
        [
            dict(
                key=key,
                name=name,
                description=description,
                website_url=url,
                registry_name=registry,
                trusted_key=trusted,
                position=position,
            )
            for position, (key, name, description, url, registry, trusted) in enumerate(CATALOG)
        ],
    )


def downgrade() -> None:
    op.drop_table("mcp_curated_servers")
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
