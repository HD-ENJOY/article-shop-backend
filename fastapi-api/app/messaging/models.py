from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Index, text, Uuid, String, DateTime, func, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class OutboxEvent(Base):
    __tablename__ = 'outbox_event'
    __table_args__ = (
        Index(
            "ix_outbox_events_pending",
            "created_at",
            "id",
            postgresql_where=text("published_at IS NULL")
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    event_type: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ArticleApprovalNotice(Base):
    __tablename__ = "article_approval_notices"

    event_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    article_id: Mapped[int] = mapped_column(Integer)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
