"""initial storage schema"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "crawls",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("url_base", sa.String(length=2048), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "running", "done", "error", name="crawl_status"),
            nullable=False,
        ),
        sa.Column("total_urls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("config_json", sa.Text(), nullable=True),
    )
    op.create_table(
        "pages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("crawl_id", sa.Integer(), sa.ForeignKey("crawls.id"), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("url_canonica", sa.String(length=2048), nullable=True),
        sa.Column("status_http", sa.Integer(), nullable=True),
        sa.Column("redirect_url", sa.String(length=2048), nullable=True),
        sa.Column("content_type", sa.String(length=255), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=True),
        sa.Column("title_length", sa.Integer(), nullable=True),
        sa.Column("meta_description", sa.Text(), nullable=True),
        sa.Column("meta_description_length", sa.Integer(), nullable=True),
        sa.Column("h1", sa.Text(), nullable=True),
        sa.Column("h1_count", sa.Integer(), nullable=True),
        sa.Column("h2_count", sa.Integer(), nullable=True),
        sa.Column("canonical_tag", sa.String(length=2048), nullable=True),
        sa.Column("meta_robots", sa.String(length=255), nullable=True),
        sa.Column("indexable", sa.Boolean(), nullable=True),
        sa.Column("crawl_depth", sa.Integer(), nullable=True),
        sa.Column("response_time_ms", sa.Float(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("inlinks_count", sa.Integer(), nullable=True),
        sa.Column("outlinks_count", sa.Integer(), nullable=True),
        sa.Column("has_schema_org", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "issues",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("page_id", sa.Integer(), sa.ForeignKey("pages.id"), nullable=True),
        sa.Column("crawl_id", sa.Integer(), sa.ForeignKey("crawls.id"), nullable=False),
        sa.Column("tipo", sa.String(length=255), nullable=False),
        sa.Column(
            "severidade",
            sa.Enum("critical", "warning", "info", name="issue_severity"),
            nullable=False,
        ),
        sa.Column("descricao", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("crawl_id", sa.Integer(), sa.ForeignKey("crawls.id"), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=False),
        sa.Column("target_url", sa.String(length=2048), nullable=False),
        sa.Column("anchor_text", sa.Text(), nullable=True),
        sa.Column("rel", sa.String(length=255), nullable=True),
        sa.Column("is_internal", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "images",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("page_id", sa.Integer(), sa.ForeignKey("pages.id"), nullable=False),
        sa.Column("src", sa.String(length=2048), nullable=False),
        sa.Column("alt", sa.Text(), nullable=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("missing_alt", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_table("images")
    op.drop_table("links")
    op.drop_table("issues")
    op.drop_table("pages")
    op.drop_table("crawls")
