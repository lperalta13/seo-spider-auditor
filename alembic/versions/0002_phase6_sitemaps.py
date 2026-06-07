"""phase 6 sitemaps"""

from alembic import op
import sqlalchemy as sa

revision = "0002_phase6_sitemaps"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "pages",
        sa.Column("sitemap_url", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "sitemap_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("crawl_id", sa.Integer(), sa.ForeignKey("crawls.id"), nullable=False),
        sa.Column("page_id", sa.Integer(), sa.ForeignKey("pages.id"), nullable=True),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("lastmod", sa.String(length=255), nullable=True),
        sa.Column("changefreq", sa.String(length=64), nullable=True),
        sa.Column("priority", sa.Float(), nullable=True),
        sa.Column("news_title", sa.Text(), nullable=True),
        sa.Column("news_publication_date", sa.String(length=255), nullable=True),
        sa.Column("news_publication_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("sitemap_entries")
    op.drop_column("pages", "sitemap_url")
