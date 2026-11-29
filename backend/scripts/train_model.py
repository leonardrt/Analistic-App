"""
Entrenamiento del modelo lr_v1.

Uso:
    cd backend
    python scripts/train_model.py

Requisitos:
  - Backend configurado con DATABASE_URL válida
  - Al menos 50 partidos finalizados en la BD
  - scikit-learn instalado (incluido en requirements.txt)

El modelo se guarda en backend/models/lr_v1.joblib.
Una vez guardado, el predictor lo usa automáticamente.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Permite ejecutar desde el directorio backend/
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database import db_session
from app.engine import model_store
from app.engine.model_trainer import MIN_TRAIN_GAMES, train


def main() -> None:
    print("Analistic — Entrenamiento lr_v1")
    print("=" * 40)

    if model_store.is_model_available():
        print(f"Modelo existente encontrado en: {model_store.MODEL_PATH}")
        resp = input("¿Reentrenar? [s/N]: ").strip().lower()
        if resp not in ("s", "si", "sí", "y", "yes"):
            print("Cancelado.")
            return

    print(f"\nConsultando partidos finalizados (mínimo {MIN_TRAIN_GAMES})...")

    with db_session() as db:
        try:
            model, metrics = train(db)
        except ValueError as exc:
            print(f"\nERROR: {exc}")
            print("Sugerencia: sincroniza más partidos antes de entrenar.")
            sys.exit(1)

    print("\nResultados de validación cruzada (5-fold):")
    print(f"  Muestras de entrenamiento : {metrics.n_samples}")
    print(f"  Accuracy (CV)             : {metrics.cv_accuracy:.1%}")
    print(f"  Brier score (CV)          : {metrics.cv_brier:.4f}  (referencia coin-flip=0.25)")
    print(f"  Accuracy (train)          : {metrics.train_accuracy:.1%}")
    print(f"  Variables                 : {', '.join(metrics.feature_names)}")

    # Guardar modelo
    model_store.save_model(model)
    print(f"\nModelo guardado en: {model_store.MODEL_PATH}")
    print("El predictor usará lr_v1 en la próxima solicitud.")


if __name__ == "__main__":
    main()
