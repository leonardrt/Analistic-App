from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """
    Usuario de la plataforma.

    Tiers de suscripción:
      free    → predicciones ELO básicas, rankings
      premium → + value indicators (EV), + datos completos de validación
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Roles: "user" | "admin"
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="user")

    # Suscripción: "free" | "premium"
    subscription_tier: Mapped[str] = mapped_column(
        String(20), nullable=False, default="free"
    )
    # None = sin expiración explícita (admin puede establecerla)
    subscription_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )

    def is_premium(self) -> bool:
        """True si el usuario tiene tier premium activo."""
        if self.subscription_tier != "premium":
            return False
        if self.subscription_expires_at is None:
            return True
        return datetime.now(timezone.utc) < self.subscription_expires_at

    def __repr__(self) -> str:
        return f"<User {self.email} tier={self.subscription_tier}>"
