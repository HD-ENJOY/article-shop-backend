from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Numeric,
    String,
    false,
    func
)
from sqlalchemy.orm import Mapped, mapped_column, relationships, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.users.models import User


class Article(Base):
    __tablename__ = "articles"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_articles_price_nonnegative"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    excerpt: Mapped[str] = mapped_column(String(500))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    is_deleted: Mapped[bool] = mapped_column(server_default=false())

    author: Mapped["User"] = relationship(
        back_populates="articles",
        lazy="raise"
    )
