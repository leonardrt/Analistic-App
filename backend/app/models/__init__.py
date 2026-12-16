"""
Importa todos los modelos para que Alembic los detecte automáticamente
al ejecutar `alembic revision --autogenerate`.
"""
from app.models.team import Team  # noqa: F401
from app.models.game import Game  # noqa: F401
from app.models.elo import TeamElo  # noqa: F401
from app.models.prediction import Prediction  # noqa: F401
from app.models.odds import Odds  # noqa: F401
from app.models.log import DataSourceLog  # noqa: F401
# Players (Fase 2b)
from app.models.player import Player  # noqa: F401
from app.models.player_team_history import PlayerTeamHistory  # noqa: F401
from app.models.player_season_stats import PlayerSeasonStats  # noqa: F401
from app.models.player_game_log import PlayerGameLog  # noqa: F401
from app.models.player_availability import PlayerAvailability  # noqa: F401
