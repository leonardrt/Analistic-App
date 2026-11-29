"""
Entrenamiento del modelo de Logistic Regression (lr_v1).

El modelo es un upgrade del ELO baseline que añade:
  - Diferencia de descanso entre equipos
  - Forma reciente (W% últimos 10 partidos)
  - Indicador de back-to-back

Solo se activa cuando hay suficientes datos históricos (MIN_TRAIN_GAMES).
Si el LR mejora el Brier score vs ELO puro, se usa; sino se mantiene ELO.

Uso:
    from app.engine.model_trainer import train
    from app.engine.model_store import save_model

    with db_session() as db:
        model, metrics = train(db)
        save_model(model)
        print(metrics)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.engine.features import build_features
from app.models.game import Game

logger = logging.getLogger(__name__)

MIN_TRAIN_GAMES = 50          # Mínimo de partidos para entrenar
FEATURE_NAMES = [
    "elo_diff",
    "rest_diff",
    "home_form",
    "away_form",
    "home_b2b",
    "away_b2b",
]


@dataclass
class TrainMetrics:
    n_samples: int
    cv_accuracy: float    # Accuracy promedio 5-fold CV
    cv_brier: float       # Brier score promedio 5-fold CV (menor = mejor)
    train_accuracy: float # Accuracy sobre todos los datos de entrenamiento
    feature_names: list[str]


def train(db: Session) -> tuple[object, TrainMetrics]:
    """
    Entrena LogisticRegression sobre todos los partidos finalizados en la BD.

    Args:
        db: SQLAlchemy session.

    Returns:
        (model, metrics) — modelo entrenado + métricas de validación cruzada.

    Raises:
        ValueError: si hay menos de MIN_TRAIN_GAMES partidos.
        ImportError: si scikit-learn no está instalado.
    """
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_score
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import Pipeline

    games = (
        db.query(Game)
        .filter(
            Game.status == "final",
            Game.home_score.is_not(None),
            Game.away_score.is_not(None),
        )
        .all()
    )

    if len(games) < MIN_TRAIN_GAMES:
        raise ValueError(
            f"Datos insuficientes para entrenar: {len(games)} partidos finalizados, "
            f"se necesitan al menos {MIN_TRAIN_GAMES}."
        )

    X: list[list[float]] = []
    y: list[int] = []
    skipped = 0

    for game in games:
        try:
            features = build_features(game.id, db)
        except ValueError:
            skipped += 1
            continue

        if features.data_quality == "insufficient":
            skipped += 1
            continue

        X.append(features.to_lr_vector())
        y.append(1 if game.home_score > game.away_score else 0)

    if len(X) < MIN_TRAIN_GAMES:
        raise ValueError(
            f"Muestras válidas insuficientes: {len(X)} (se omitieron {skipped} por datos incompletos)."
        )

    logger.info("Entrenando lr_v1 con %d muestras (%d omitidas)", len(X), skipped)

    # Pipeline: estandarización + regresión logística
    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("lr", LogisticRegression(max_iter=500, random_state=42, C=1.0)),
    ])

    # Validación cruzada 5-fold
    cv_acc = cross_val_score(pipeline, X, y, cv=5, scoring="accuracy")
    cv_brier = cross_val_score(pipeline, X, y, cv=5, scoring="neg_brier_score")

    # Entrena sobre todos los datos
    pipeline.fit(X, y)
    train_acc = pipeline.score(X, y)

    metrics = TrainMetrics(
        n_samples=len(X),
        cv_accuracy=float(cv_acc.mean()),
        cv_brier=float(-cv_brier.mean()),
        train_accuracy=float(train_acc),
        feature_names=FEATURE_NAMES,
    )

    logger.info(
        "lr_v1 entrenado: cv_acc=%.3f cv_brier=%.4f",
        metrics.cv_accuracy,
        metrics.cv_brier,
    )

    return pipeline, metrics
