from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Configuración central.  Todos los valores se leen de variables de entorno
    o del archivo .env en la raíz del backend.
    """

    # Base de datos
    database_url: str = (
        "postgresql://analistic:analistic@localhost:5432/analistic_db"
    )

    # Modo demo — True: usa fixtures JSON en lugar de APIs reales
    demo_mode: bool = True

    # APIs externas
    balldontlie_api_key: str = ""
    the_odds_api_key: str = ""

    # Temporada activa
    nba_current_season: int = 2026
    mlb_current_season: int = 2026
    soccer_current_season: int = 2026   # 2026 = temporada 2026-27
    nfl_current_season: int = 2026

    # APIs externas — soccer
    football_data_api_key: str = ""     # https://www.football-data.org (free tier)
    # Competición por defecto (PL=Premier League, PD=La Liga, BL1=Bundesliga, etc.)
    soccer_competition: str = "PL"

    # Autenticación JWT
    jwt_secret_key: str = "analistic-dev-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 30

    # Servidor
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_debug: bool = True

    # Logging
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
