"""Create article likes."""

import sqlalchemy as sa
from alembic import op

revision = "af71d57e6a19"
down_revision = "223a43309e8f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "article_likes",
        sa.Column("article_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["article_id"], ["articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("article_id", "user_id"),
    )
    op.create_index("ix_article_likes_user_id", "article_likes", ["user_id"])


def downgrade() -> None:
    op.drop_table("article_likes")
