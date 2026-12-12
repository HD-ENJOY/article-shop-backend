"""complete users and create articles

Revision ID: ee625f55ce07
Revises: 3e82f451c2ef
Create Date: 2026-12-11 17:39:21.361476

"""
from typing import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "ee625f55ce07"
down_revision: str | Sequence[str] | None = "3e82f451c2ef"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ADD COLUMN requires the PostgreSQL enum type to exist first.
    op.execute("CREATE TYPE user_role AS ENUM ('User', 'Writer', 'Approver', 'Admin')")
    op.add_column(
        "users",
        sa.Column("amount", sa.Numeric(12, 2), server_default=sa.text("0"), nullable=False),
    )
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.Enum("User", "Writer", "Approver", "Admin", name="user_role"),
            server_default="User",
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.alter_column("users", "first_name", existing_type=sa.String(100), nullable=True)
    op.alter_column("users", "last_name", existing_type=sa.String(100), nullable=True)

    op.create_table(
        "articles",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("excerpt", sa.String(500), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.Column(
            "status",
            sa.Enum("draft", "approved", name="article_status"),
            server_default=sa.text("'draft'::article_status"),
            nullable=False,
        ),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.CheckConstraint("price >= 0", name="ck_articles_price_nonnegative"),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("articles")
    op.execute("DROP TYPE article_status")
    op.alter_column("users", "last_name", existing_type=sa.String(100), nullable=False)
    op.alter_column("users", "first_name", existing_type=sa.String(100), nullable=False)
    op.drop_column("users", "is_deleted")
    op.drop_column("users", "role")
    op.drop_column("users", "amount")
    op.execute("DROP TYPE user_role")
