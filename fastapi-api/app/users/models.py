from decimal import Decimal

from sqlalchemy import Enum, Identity, Numeric, String, Text, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.users.roles import Role


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    user_name: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=text("0"))
    role: Mapped[Role] = mapped_column(
        Enum(Role, name="user_role", values_callable=lambda roles: [role.value for role in roles]),
        server_default=Role.USER.value)
    is_deleted: Mapped[bool] = mapped_column(server_default=false())
