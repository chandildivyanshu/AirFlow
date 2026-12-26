"""Refresh curated entries from the MCP Servers official directory.

The directory's official badge records provenance only. Hosted endpoints below
were checked against vendor documentation. Unsupported entries remain browse-only.
"""

import importlib

import sqlalchemy as sa
from alembic import op

revision = "0009_official_directory"
down_revision = "0008_curated_catalog"
branch_labels = None
depends_on = None

# key, name, description, directory path, vendor documentation, hosted OAuth endpoint
CATALOG = [
    (
        "github",
        "GitHub",
        "Browse repositories, issues, and pull requests.",
        "github-mcp-server",
        "https://github.com/github/github-mcp-server",
        "https://api.githubcopilot.com/mcp/",
    ),
    (
        "linear",
        "Linear",
        "Work with issues, projects, and planning.",
        "linear-mcp",
        "https://linear.app/docs/mcp",
        "https://mcp.linear.app/mcp",
    ),
    (
        "atlassian",
        "Atlassian",
        "Search and work with Jira and Confluence.",
        "atlassian-mcp-server",
        "https://support.atlassian.com/rovo/kb/accessing-rovo-mcp-server-when-using-your-own-identity-provider/",
        "https://mcp.atlassian.com/v1/mcp",
    ),
    (
        "cloudflare",
        "Cloudflare",
        "Work with Cloudflare developer services.",
        "cloudflare/mcp-server-cloudflare",
        "https://developers.cloudflare.com/agents/model-context-protocol/cloudflare/servers-for-cloudflare/",
        "https://mcp.cloudflare.com/mcp",
    ),
    (
        "context7",
        "Context7",
        "Retrieve library documentation and code examples.",
        "context7-mcp-server",
        "https://context7.com/docs/howto/oauth",
        "https://mcp.context7.com/mcp/oauth",
    ),
    (
        "supabase",
        "Supabase",
        "Inspect and manage Supabase projects.",
        "supabase-mcp-server",
        "https://supabase.com/docs/guides/getting-started/mcp",
        "https://mcp.supabase.com/mcp",
    ),
    (
        "sentry",
        "Sentry",
        "Investigate errors, traces, and performance.",
        "sentry-mcp-server",
        "https://docs.sentry.io/ai/mcp/",
        "https://mcp.sentry.dev/mcp",
    ),
    (
        "stripe",
        "Stripe",
        "Work with Stripe payments and billing data.",
        "stripe-mcp-server",
        "https://docs.stripe.com/mcp",
        "https://mcp.stripe.com",
    ),
    (
        "vercel",
        "Vercel",
        "Inspect projects, deployments, and documentation.",
        "vercel-mcp",
        "https://vercel.com/docs/agent-resources/vercel-mcp",
        "https://mcp.vercel.com",
    ),
    (
        "notion",
        "Notion",
        "Search and work with Notion pages and data sources.",
        "notion-mcp-server",
        "https://developers.notion.com/guides/mcp/get-started-with-mcp",
        "https://mcp.notion.com/mcp",
    ),
    (
        "slack",
        "Slack",
        "Search and work with workspace conversations.",
        "slack-mcp",
        "https://docs.slack.dev/ai/slack-mcp-server/",
        "https://mcp.slack.com/mcp",
    ),
    (
        "figma",
        "Figma",
        "Inspect design files and design context.",
        "figma-mcp",
        "https://developers.figma.com/docs/figma-mcp-server/",
        "https://mcp.figma.com/mcp",
    ),
    (
        "tavily",
        "Tavily",
        "Search, extract, and map web content.",
        "tavily-mcp-server",
        "https://docs.tavily.com/documentation/mcp",
        "https://mcp.tavily.com/mcp",
    ),
    (
        "neon",
        "Neon",
        "Inspect and manage Neon database projects.",
        "neondatabase/mcp-server-neon",
        "https://neon.com/docs/ai/neon-mcp-server",
        "https://mcp.neon.tech/mcp",
    ),
    (
        "posthog",
        "PostHog",
        "Explore product analytics and feature flags.",
        "PostHog/mcp",
        "https://posthog.com/docs/model-context-protocol",
        "https://mcp.posthog.com/mcp",
    ),
    (
        "hubspot",
        "HubSpot",
        "Work with HubSpot CRM records.",
        "hubspot-mcp",
        "https://developers.hubspot.com/ai-tools/mcp",
        None,
    ),
    (
        "asana",
        "Asana",
        "Search tasks, projects, and work tracking.",
        "asana-mcp",
        "https://developers.asana.com/docs/integrating-with-asanas-mcp-server",
        None,
    ),
    (
        "canva",
        "Canva",
        "Work with Canva designs and assets.",
        "canva-mcp",
        "https://www.canva.dev/docs/apps/mcp/access/",
        None,
    ),
    (
        "zoom",
        "Zoom",
        "Search meetings and retrieve meeting context.",
        "zoom-mcp",
        "https://developers.zoom.us/docs/mcp/servers/connect-to-zoom-mcp-servers/",
        None,
    ),
    (
        "twilio",
        "Twilio",
        "Search Twilio developer documentation.",
        "twilio-mcp",
        "https://www.twilio.com/docs/ai",
        None,
    ),
    (
        "perplexity",
        "Perplexity",
        "Search and research with Perplexity.",
        "perplexity-ask-mcp-server",
        "https://docs.perplexity.ai",
        None,
    ),
    (
        "shopify",
        "Shopify",
        "Work with Shopify store information.",
        "shopify-mcp",
        "https://shopify.dev",
        None,
    ),
    (
        "gitlab",
        "GitLab",
        "Work with GitLab projects and merge requests.",
        "gitlab-mcp",
        "https://docs.gitlab.com",
        None,
    ),
    (
        "grafana",
        "Grafana",
        "Explore dashboards, metrics, and logs.",
        "grafana/mcp-grafana",
        "https://github.com/grafana/mcp-grafana",
        None,
    ),
    (
        "azure",
        "Azure",
        "Explore Azure resources with the local Azure MCP server.",
        "azure-mcp",
        "https://learn.microsoft.com/en-us/azure/developer/azure-mcp-server/",
        None,
    ),
    (
        "docker",
        "Docker",
        "Discover and manage local MCP tools.",
        "docker-mcp-toolkit",
        "https://docs.docker.com/ai/mcp-catalog-and-toolkit/",
        None,
    ),
    (
        "aws",
        "AWS Core",
        "Explore AWS development resources.",
        "awslabs/core-mcp-server",
        "https://github.com/awslabs/mcp",
        None,
    ),
]


def upgrade() -> None:
    op.add_column("mcp_curated_servers", sa.Column("source_url", sa.Text()))
    op.add_column("mcp_curated_servers", sa.Column("remote_url", sa.Text()))
    op.add_column(
        "mcp_curated_servers",
        sa.Column("oauth_supported", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    table = sa.table(
        "mcp_curated_servers",
        sa.column("key", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("website_url", sa.Text),
        sa.column("registry_name", sa.String),
        sa.column("trusted_key", sa.String),
        sa.column("position", sa.Integer),
        sa.column("source_url", sa.Text),
        sa.column("remote_url", sa.Text),
        sa.column("oauth_supported", sa.Boolean),
    )
    # This table contains only application-curated metadata. Connections are stored separately.
    op.execute(table.delete())
    op.bulk_insert(
        table,
        [
            dict(
                key=key,
                name=name,
                description=description,
                website_url=vendor,
                registry_name=None,
                trusted_key=None,
                position=position,
                source_url=f"https://mcpservers.org/servers/{path}",
                remote_url=remote,
                oauth_supported=remote is not None,
            )
            for position, (key, name, description, path, vendor, remote) in enumerate(CATALOG)
        ],
    )


def downgrade() -> None:
    previous = importlib.import_module("migrations.versions.0008_curated_catalog")
    table = sa.table(
        "mcp_curated_servers",
        sa.column("key", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("website_url", sa.Text),
        sa.column("registry_name", sa.String),
        sa.column("trusted_key", sa.String),
        sa.column("position", sa.Integer),
    )
    op.execute(table.delete())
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
            for position, (key, name, description, url, registry, trusted) in enumerate(
                previous.CATALOG
            )
        ],
    )
    op.drop_column("mcp_curated_servers", "oauth_supported")
    op.drop_column("mcp_curated_servers", "remote_url")
    op.drop_column("mcp_curated_servers", "source_url")
