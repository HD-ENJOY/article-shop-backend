from datetime import datetime
from decimal import Decimal
from enum import StrEnum

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Role(StrEnum):
    USER = "User"
    WRITER = "Writer"
    APPROVER = "Approver"
    ADMIN = "Admin"


class ArticleStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(sa.Identity(), primary_key=True)
    user_name: Mapped[str] = mapped_column(sa.String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(sa.Text)

    first_name: Mapped[str | None] = mapped_column(sa.String(100))
    last_name: Mapped[str | None] = mapped_column(sa.String(100))
    amount: Mapped[Decimal] = mapped_column(
        sa.Numeric(12, 2), server_default=sa.text("0")
    )
    role: Mapped[Role] = mapped_column(
        sa.Enum(
            Role,
            name="user_role",
            values_callable=lambda roles: [role.value for role in roles],
        ),
        server_default=Role.USER.value,
    )
    is_deleted: Mapped[bool] = mapped_column(server_default=sa.false())

    articles: Mapped[list["Article"]] = relationship(
        back_populates="author", lazy="raise", passive_deletes="all"
    )


class Article(Base):
    __tablename__ = "articles"
    __table_args__ = (
        sa.CheckConstraint("price >= 0", name="ck_articles_price_nonnegative"),
    )

    id: Mapped[int] = mapped_column(sa.Identity(), primary_key=True)
    title: Mapped[str] = mapped_column(sa.String(200))
    excerpt: Mapped[str] = mapped_column(sa.String(500))
    price: Mapped[Decimal] = mapped_column(sa.Numeric(10, 2))
    status: Mapped[ArticleStatus] = mapped_column(
        sa.Enum(
            ArticleStatus,
            name="article_status",
            values_callable=lambda statuses: [status.value for status in statuses],
        ),
        server_default=sa.text("'draft'::article_status"),
    )
    published_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    author_id: Mapped[int] = mapped_column(
        sa.ForeignKey("users.id", ondelete="RESTRICT")
    )
    is_deleted: Mapped[bool] = mapped_column(server_default=sa.false())

    author: Mapped[User] = relationship(back_populates="articles", lazy="raise")
