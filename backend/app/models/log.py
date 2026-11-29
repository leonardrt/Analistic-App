from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class DataSourceLog(Base):
    """
    Registro de cada llamada a proveedores externos.
    Permite auditar costos, errores y frecuencias de actualización.
    """

    __tablename__ = "data_source_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Proveedor (ej. "balldontlie", "the_odds_api", "nba_official")
    provider: Mapped[str] = mapped_column(String(50), nullable=False)

    # Endpoint o método consultado
    endpoint: Mapped[str | None] = mapped_column(String(200))

    # success | error | rate_limited | demo
    status: Mapped[str] = mapped_column(String(20), nullable=False)

    records_fetched: Mapped[int] = mapped_column(Integer, default=0)

    # Mensaje de error (solo cuando status != "success")
    error_detail: Mapped[str | None] = mapped_column(Text)

    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now
    )

    response_ms: Mapped[int | None] = mapped_column(Integer)

    def __repr__(self) -> str:
        return (
            f"<DataSourceLog {self.provider}/{self.endpoint} "
            f"status={self.status} records={self.records_fetched}>"
        )
