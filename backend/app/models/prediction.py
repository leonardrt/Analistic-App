from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Prediction(Base):
    """
    Pronóstico emitido para un partido.
    Se versiona: cada recálculo genera un nuevo registro y referencia al anterior.
    Nunca se modifica ni elimina un registro existente.
    """

    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"), nullable=False)

    # Versión del modelo que emitió este pronóstico (ej. "elo_v1")
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)

    # ── Probabilidades ──────────────────────────────────────────────────────
    # NBA/MLB/NFL: home_win_prob + away_win_prob == 1.0 (dentro de redondeo)
    # Soccer:      home_win_prob + draw_prob + away_win_prob == 1.0
    # Si data_quality == "insufficient" estos valores son NULL.
    home_win_prob: Mapped[float | None] = mapped_column(Float)
    draw_prob: Mapped[float | None] = mapped_column(Float)   # Solo soccer
    away_win_prob: Mapped[float | None] = mapped_column(Float)

    # low | medium | high
    confidence: Mapped[str | None] = mapped_column(String(20))

    # ok | degraded | insufficient
    data_quality: Mapped[str] = mapped_column(String(20), default="ok")

    # Snapshot de las variables usadas (para reproducibilidad)
    features_snapshot: Mapped[dict | None] = mapped_column(JSON)

    # true cuando el pronóstico se calculó con datos de demostración
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    # Cuándo se emitió
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    # ── Validación post-partido ──────────────────────────────────────────────
    # Se rellena cuando el partido termina
    brier_score: Mapped[float | None] = mapped_column(Float)

    # ── Versionado ──────────────────────────────────────────────────────────
    previous_prediction_id: Mapped[int | None] = mapped_column(
        ForeignKey("predictions.id"), nullable=True
    )
    change_reason: Mapped[str | None] = mapped_column(Text)

    # Relaciones
    game: Mapped["Game"] = relationship("Game", back_populates="predictions")  # noqa: F821

    def __repr__(self) -> str:
        p = f"{self.home_win_prob:.1%}" if self.home_win_prob is not None else "N/A"
        return f"<Prediction game={self.game_id} home_win={p} model={self.model_version}>"
