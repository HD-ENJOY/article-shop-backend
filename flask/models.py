from datetime import datetime
from decimal import Decimal
from enum import StrEnum, unique
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Role(StrEnum):
    USER = "User"
    WRITER = "Writer"
    APPROVER = "Approver"
    ADMIN = "Admin"


@unique
class Permission(StrEnum):
    # Articles
    READ_ARTICLES = "READ_ARTICLES"
    CREATE_ARTICLES = "CREATE_ARTICLES"
    EDIT_OWN_ARTICLES = "EDIT_OWN_ARTICLES"
    DELETE_OWN_ARTICLES = "DELETE_OWN_ARTICLES"
    LIKE_ARTICLES = "LIKE_ARTICLES"

    # Moderation
    MODERATE_ARTICLES = "MODERATE_ARTICLES"
    APPROVE_ARTICLES = "APPROVE_ARTICLES"

    # Administration
    VIEW_USERS = "VIEW_USERS"
    MANAGE_ROLES = "MANAGE_ROLES"
    MANAGE_PERMISSIONS = "MANAGE_PERMISSIONS"


@unique
class PermissionEffect(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"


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
        sa.Numeric(12, 2),
        server_default=sa.text("0"),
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

    token_version: Mapped[int] = mapped_column(sa.Integer, server_default=sa.text("0"))

    articles: Mapped[list["Article"]] = relationship(
        back_populates="author",
        lazy="raise",
        passive_deletes="all",
    )

    permission_overrides: Mapped[list["UserPermission"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="raise",
    )


class UserPermission(Base):
    __tablename__ = "user_permissions"

    __table_args__ = (
        sa.UniqueConstraint(
            "user_id",
            "permission",
            name="uq_user_permissions_user_id_permission",
        ),
    )

    id: Mapped[int] = mapped_column(
        sa.Identity(),
        primary_key=True,
    )

    user_id: Mapped[int] = mapped_column(
        sa.ForeignKey("users.id", ondelete="CASCADE"),
    )

    permission: Mapped[Permission] = mapped_column(
        sa.Enum(
            Permission,
            name="permission",
            values_callable=lambda permissions: [
                permission.value for permission in permissions
            ],
        ),
    )

    effect: Mapped[PermissionEffect] = mapped_column(
        sa.Enum(
            PermissionEffect,
            name="permission_effect",
            values_callable=lambda effects: [effect.value for effect in effects],
        ),
    )

    user: Mapped[User] = relationship(
        back_populates="permission_overrides",
        lazy="raise",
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
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
    )
    author_id: Mapped[int] = mapped_column(
        sa.ForeignKey("users.id", ondelete="RESTRICT"),
    )
    is_deleted: Mapped[bool] = mapped_column(server_default=sa.false())

    author: Mapped[User] = relationship(back_populates="articles", lazy="raise")


class OutboxEvent(Base):
    __tablename__ = "outbox_event"
    __table_args__ = (
        sa.Index(
            "ix_outbox_events_pending",
            "created_at",
            "id",
            postgresql_where=sa.text("published_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    event_type: Mapped[str] = mapped_column(sa.String(100))
    payload: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class ArticleLike(Base):
    __tablename__ = "article_likes"

    article_id: Mapped[int] = mapped_column(
        sa.ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class ArticleApprovalNotice(Base):
    __tablename__ = "article_approval_notices"

    event_id: Mapped[UUID] = mapped_column(
        sa.Uuid,
        primary_key=True,
    )

    article_id: Mapped[int] = mapped_column(
        sa.Integer,
    )

    recorded_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
    )
