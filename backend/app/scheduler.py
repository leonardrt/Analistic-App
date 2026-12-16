"""
Scheduler de actualizaciones automáticas (APScheduler).

Frecuencias por tipo de dato:
  - Partidos de hoy       → cada 30 min durante horario NBA (17:00-02:00 UTC)
  - Resultados recientes  → cada hora
  - Equipos               → una vez al día (datos casi estáticos)

No se reentrenan modelos automáticamente.
Los modelos nuevos requieren validación manual antes de reemplazar al activo.
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.config import settings

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def _sync_today():
    """Sincroniza partidos del día y actualiza ELOs de los recién terminados."""
    from app.connectors.balldontlie import BallDontLieConnector
    from app.database import db_session
    from app.ingestion.sync_games import sync_games

    connector = BallDontLieConnector(
        api_key=settings.balldontlie_api_key,
        is_demo=settings.demo_mode,
    )
    with db_session() as db:
        stats = sync_games(db, connector)
        logger.info("sync_today: %s", stats)


def _sync_teams():
    """Sincroniza lista de equipos (datos casi estáticos)."""
    from app.connectors.balldontlie import BallDontLieConnector
    from app.database import db_session
    from app.ingestion.sync_teams import sync_teams

    connector = BallDontLieConnector(
        api_key=settings.balldontlie_api_key,
        is_demo=settings.demo_mode,
    )
    with db_session() as db:
        count = sync_teams(db, connector)
        logger.info("sync_teams: %d equipos", count)


def _sync_odds():
    """
    Sincroniza cuotas de The Odds API para los partidos próximos.

    Se ejecuta una vez al día a las 14:00 UTC (pre-game NBA).
    Respeta el límite de 500 req/mes del free tier.
    En modo demo usa el fixture 'theoddsapi_odds.json'.
    """
    from app.connectors.theoddsapi import TheOddsAPIConnector
    from app.database import db_session
    from app.ingestion.sync_odds import sync_odds

    connector = TheOddsAPIConnector(
        api_key=settings.the_odds_api_key,
        is_demo=settings.demo_mode,
    )
    with db_session() as db:
        stats = sync_odds(db, connector)
        logger.info("sync_odds: %s", stats)


def _sync_mlb_today():
    """Sincroniza partidos MLB del día y actualiza ELOs de los recién terminados."""
    from app.connectors.mlbstatsapi import MLBStatsAPIConnector
    from app.database import db_session
    from app.ingestion.sync_mlb_games import sync_mlb_games

    connector = MLBStatsAPIConnector(is_demo=settings.demo_mode)
    with db_session() as db:
        stats = sync_mlb_games(db, connector)
        logger.info("sync_mlb_today: %s", stats)


def _sync_mlb_teams():
    """Sincroniza lista de equipos MLB (datos casi estáticos)."""
    from app.connectors.mlbstatsapi import MLBStatsAPIConnector
    from app.database import db_session
    from app.ingestion.sync_mlb_teams import sync_mlb_teams

    connector = MLBStatsAPIConnector(is_demo=settings.demo_mode)
    with db_session() as db:
        count = sync_mlb_teams(db, connector)
        logger.info("sync_mlb_teams: %d equipos", count)


def _sync_soccer_today():
    """Sincroniza partidos de soccer del día."""
    from app.connectors.footballdataapi import FootballDataAPIConnector
    from app.database import db_session
    from app.ingestion.sync_soccer_games import sync_soccer_games

    connector = FootballDataAPIConnector(
        api_key=settings.football_data_api_key,
        is_demo=settings.demo_mode,
    )
    with db_session() as db:
        stats = sync_soccer_games(db, connector)
        logger.info("sync_soccer_today: %s", stats)


def _sync_soccer_teams():
    """Sincroniza equipos de soccer (datos casi estáticos)."""
    from app.connectors.footballdataapi import FootballDataAPIConnector
    from app.database import db_session
    from app.ingestion.sync_soccer_teams import sync_soccer_teams

    connector = FootballDataAPIConnector(
        api_key=settings.football_data_api_key,
        is_demo=settings.demo_mode,
    )
    with db_session() as db:
        count = sync_soccer_teams(db, connector)
        logger.info("sync_soccer_teams: %d equipos", count)


def _sync_nfl_today():
    """Sincroniza partidos NFL del día (domingo principalmente)."""
    from app.connectors.espn_nfl import ESPNNFLConnector
    from app.database import db_session
    from app.ingestion.sync_nfl_games import sync_nfl_games

    connector = ESPNNFLConnector(is_demo=settings.demo_mode)
    with db_session() as db:
        stats = sync_nfl_games(db, connector)
        logger.info("sync_nfl_today: %s", stats)


def _sync_nfl_teams():
    """Sincroniza equipos NFL (datos casi estáticos)."""
    from app.connectors.espn_nfl import ESPNNFLConnector
    from app.database import db_session
    from app.ingestion.sync_nfl_teams import sync_nfl_teams

    connector = ESPNNFLConnector(is_demo=settings.demo_mode)
    with db_session() as db:
        count = sync_nfl_teams(db, connector)
        logger.info("sync_nfl_teams: %d equipos", count)


def _predict_upcoming() -> None:
    """
    Genera predicciones pre-partido para todos los juegos programados
    en las próximas 48 horas que aún no tienen pronóstico.

    Se ejecuta 3 veces al día (09:00, 15:00, 21:00 UTC) para cubrir
    todos los deportes y zonas horarias.

    - 09:00 UTC: cubre Soccer europeo (partidos de tarde/noche local)
    - 15:00 UTC: cubre NBA/NFL (tras sync_odds de 14:00)
    - 21:00 UTC: captura partidos tarde añadidos al calendario

    Solo genera predicciones nuevas; no sobreescribe las existentes.
    Los errores por partido se registran individualmente y no detienen el lote.
    """
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import not_, exists as sa_exists

    from app.database import db_session
    from app.engine.predictor import predict_game
    from app.models.game import Game
    from app.models.prediction import Prediction

    now = datetime.now(timezone.utc)
    lookahead = now + timedelta(hours=48)

    with db_session() as db:
        no_pred = ~sa_exists(
            db.query(Prediction.id)
            .filter(Prediction.game_id == Game.id)
            .correlate(Game)
            .subquery()
        )

        upcoming = (
            db.query(Game)
            .filter(
                Game.status == "scheduled",
                Game.scheduled_at > now,
                Game.scheduled_at <= lookahead,
                no_pred,
            )
            .all()
        )

        generated = 0
        errors = 0
        for game in upcoming:
            try:
                predict_game(game.id, db)
                generated += 1
            except Exception as exc:
                logger.warning(
                    "predict_upcoming: error partido %d (%s): %s",
                    game.id, game.sport, exc,
                )
                errors += 1

        db.commit()
        logger.info(
            "predict_upcoming: %d predicciones generadas, %d errores (ventana +48h)",
            generated, errors,
        )


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return

    _scheduler = BackgroundScheduler(timezone="UTC")

    # Partidos de hoy — cada 30 min de 17:00 a 02:00 UTC
    _scheduler.add_job(
        _sync_today,
        trigger=CronTrigger(hour="17-23,0-2", minute="0,30"),
        id="sync_today",
        replace_existing=True,
        misfire_grace_time=120,
    )

    # Equipos — una vez al día a las 06:00 UTC
    _scheduler.add_job(
        _sync_teams,
        trigger=CronTrigger(hour=6, minute=0),
        id="sync_teams",
        replace_existing=True,
    )

    # Cuotas — una vez al día a las 14:00 UTC (pre-game NBA)
    # 1 req/día × 30 días = 30 req/mes (bien dentro del límite de 500)
    _scheduler.add_job(
        _sync_odds,
        trigger=CronTrigger(hour=14, minute=0),
        id="sync_odds",
        replace_existing=True,
    )

    # MLB partidos de hoy — cada 30 min de 17:00 a 03:00 UTC (temporada abr-oct)
    _scheduler.add_job(
        _sync_mlb_today,
        trigger=CronTrigger(hour="17-23,0-3", minute="15,45"),
        id="sync_mlb_today",
        replace_existing=True,
        misfire_grace_time=120,
    )

    # MLB equipos — una vez al día a las 07:00 UTC
    _scheduler.add_job(
        _sync_mlb_teams,
        trigger=CronTrigger(hour=7, minute=0),
        id="sync_mlb_teams",
        replace_existing=True,
    )

    # Soccer — cada hora de 11:00 a 23:00 UTC (cubre Premier + Europa)
    _scheduler.add_job(
        _sync_soccer_today,
        trigger=CronTrigger(hour="11-23", minute=30),
        id="sync_soccer_today",
        replace_existing=True,
        misfire_grace_time=120,
    )

    # Soccer equipos — sábados a las 05:00 UTC (competiciones empiezan sábados)
    _scheduler.add_job(
        _sync_soccer_teams,
        trigger=CronTrigger(day_of_week="sat", hour=5, minute=0),
        id="sync_soccer_teams",
        replace_existing=True,
    )

    # NFL — domingos y lunes (días de partidos NFL)
    _scheduler.add_job(
        _sync_nfl_today,
        trigger=CronTrigger(day_of_week="sun,mon", hour="17-23,0-1", minute="0,30"),
        id="sync_nfl_today",
        replace_existing=True,
        misfire_grace_time=120,
    )

    # NFL equipos — una vez por semana los lunes a las 05:00 UTC
    _scheduler.add_job(
        _sync_nfl_teams,
        trigger=CronTrigger(day_of_week="mon", hour=5, minute=0),
        id="sync_nfl_teams",
        replace_existing=True,
    )

    # Predicciones pre-partido — 3x/día para todos los deportes
    # 09:00 UTC → Soccer europeo | 15:00 UTC → NBA/NFL (post odds) | 21:00 UTC → late games
    _scheduler.add_job(
        _predict_upcoming,
        trigger=CronTrigger(hour="9,15,21", minute=0),
        id="predict_upcoming",
        replace_existing=True,
        misfire_grace_time=300,
    )

    _scheduler.start()
    logger.info("Scheduler iniciado (modo demo=%s)", settings.demo_mode)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("Scheduler detenido")
