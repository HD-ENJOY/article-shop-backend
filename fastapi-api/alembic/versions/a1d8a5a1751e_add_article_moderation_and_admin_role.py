"""add article moderation and admin role

Revision ID: a1d8a5a1751e
Revises: 5ed63fcd34e0
Create Date: 2026-12-03 16:43:07.635748

"""
from typing import Sequence, Union

from sqlalchemy.dialects import postgresql

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'a1d8a5a1751e'
down_revision: Union[str, Sequence[str], None] = '5ed63fcd34e0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

article_status = postgresql.ENUM("draft", "approved", name="article_status", create_type=False)


def upgrade() -> None:
    op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'Admin'")
    article_status.create(op.get_bind(), checkfirst=False)

    op.add_column(
        "articles",
        sa.Column(
            "status",
            article_status,
            nullable=False,
            server_default=sa.text("'approved'::article_status")
        )
    )
    op.alter_column(
        "articles",
        "status",
        server_default=sa.text("'draft'::article_status")
    )
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column("user", "role", server_default=None)

    op.execute("CREATE TYPE user_role_previous AS ENUM ('User', 'Writer', 'Approver')")
    op.execute(
        "ALTER TABLE users ALTER COLUMN role TYPE user_role_previous "
        "USING role::text::user_role_previous"
    )
    op.execute("DROP TYPE user_role")
    op.execute("ALTER TYPE user_role_previous RENAME TO user_role")
    op.alter_column("users", "role", server_default=sa.text("'User'::user_role"))

    op.drop_column("articles", "status")
    article_status.drop(op.get_bind(), checkfirst=False)
