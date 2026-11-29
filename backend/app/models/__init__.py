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
