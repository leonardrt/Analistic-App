"""
Clase base para todos los conectores de proveedores externos.

Contrato:
  - Cada conector transforma la respuesta del proveedor al formato interno.
  - En modo demo (is_demo=True) usa fixtures JSON en lugar de llamadas reales.
  - Registra cada llamada en DataSourceLog.
  - Respeta rate limits del proveedor.
  - No expone claves privadas.
"""

from __future__ import annotations

import json
import logging
import time
from abc import ABC
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

FIXTURES_DIR = Path(__file__).parent.parent.parent / "tests" / "fixtures"


class BaseConnector(ABC):
    provider_name: str = "unknown"

    def __init__(self, is_demo: bool = False):
        self.is_demo = is_demo

    def _load_fixture(self, filename: str) -> Any:
        """Carga un fixture JSON para pruebas / modo demo."""
        path = FIXTURES_DIR / filename
        if not path.exists():
            raise FileNotFoundError(
                f"Fixture '{filename}' no encontrado en {FIXTURES_DIR}. "
                "Genera uno o activa una clave API real."
            )
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        logger.debug("Fixture cargado: %s", filename)
        return data

    def _log_result(
        self,
        db,
        endpoint: str,
        status: str,
        records: int = 0,
        error: str | None = None,
        elapsed_ms: int | None = None,
    ) -> None:
        """Persiste el resultado de la llamada en DataSourceLog."""
        from app.models.log import DataSourceLog

        entry = DataSourceLog(
            provider=self.provider_name,
            endpoint=endpoint,
            status=status,
            records_fetched=records,
            error_detail=error,
            response_ms=elapsed_ms,
        )
        db.add(entry)
        # No hacemos flush aquí; el llamador maneja la transacción.
