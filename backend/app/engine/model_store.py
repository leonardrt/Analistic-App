"""
Persistencia del modelo de Machine Learning.

El modelo entrenado se guarda como archivo .joblib en backend/models/.
No se almacena en la base de datos.

Uso:
    from app.engine.model_store import load_model, save_model, is_model_available

    model = load_model()   # None si no existe
    if model:
        prob = model.predict_proba([features_vector])[0][1]
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sklearn.linear_model import LogisticRegression

logger = logging.getLogger(__name__)

MODEL_DIR = Path(__file__).parent.parent.parent / "models"
MODEL_PATH = MODEL_DIR / "lr_v1.joblib"


def is_model_available() -> bool:
    """True si el modelo lr_v1 ya fue entrenado y guardado."""
    return MODEL_PATH.exists()


def load_model() -> "LogisticRegression | None":
    """
    Carga el modelo desde disco.
    Devuelve None si no existe (aún no fue entrenado).
    """
    if not MODEL_PATH.exists():
        logger.debug("Modelo lr_v1 no encontrado en %s — usando elo_v1", MODEL_PATH)
        return None

    try:
        import joblib
        model = joblib.load(MODEL_PATH)
        logger.debug("Modelo lr_v1 cargado desde %s", MODEL_PATH)
        return model
    except Exception as exc:
        logger.warning("No se pudo cargar modelo lr_v1: %s", exc)
        return None


def save_model(model: "LogisticRegression") -> None:
    """Guarda el modelo entrenado en disco."""
    import joblib

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    logger.info("Modelo lr_v1 guardado en %s", MODEL_PATH)


def delete_model() -> None:
    """Elimina el modelo guardado (útil en tests)."""
    if MODEL_PATH.exists():
        MODEL_PATH.unlink()
        logger.info("Modelo lr_v1 eliminado")
