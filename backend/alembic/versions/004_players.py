"""Phase 6 — Players: roster + team history + season stats + game logs + availability

Revision ID: 004
Revises: 003
Create Date: 2026-12-14

Tablas creadas:
  players              — identidad estable del jugador (bdl_id PK lógica, nba_id nullable)
  player_team_history  — pertenencia jugador-equipo por temporada (append-only)
  player_season_stats  — promedios por temporada desde nba_api (nullable por diseño)
  player_game_logs     — stats partido a partido desde nba_api
  player_availability  — historial de disponibilidad (append-only, is_stale en fallo)

Notas de diseño:
  - Todos los campos stats son NULLABLE: NULL = dato no disponible, no cero.
  - game_id en player_game_logs y player_availability es NULLABLE (cruce por fecha+matchup).
  - No se usan tipos ENUM de PostgreSQL para mantener compatibilidad con SQLite (tests).
  - player_availability es append-only: nunca DELETE, marcar is_stale=true si sync falla.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── players ───────────────────────────────────────────────────────────────
    op.create_table(
        "players",
        sa.Column("id", sa.Integer, primary_key=True),
        # bdl_id: ID de BallDontLie — fuente primaria de identidad
        sa.Column("bdl_id", sa.Integer, nullable=False, unique=True),
        # nba_id: ID de stats.nba.com — nullable hasta verificación
        sa.Column("nba_id", sa.Integer, nullable=True, unique=True),
        # True solo cuando el cruce bdl↔nba fue verificado
        sa.Column("id_verified", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("first_name", sa.String(100), nullable=False),
        sa.Column("last_name", sa.String(100), nullable=False),
        sa.Column("position", sa.String(10), nullable=True),
        sa.Column("jersey_number", sa.String(5), nullable=True),
        # BDL devuelve "6-9"; se convierte a pulgadas en ingesta
        sa.Column("height_inches", sa.Float, nullable=True),
        sa.Column("weight_pounds", sa.Integer, nullable=True),
        sa.Column("country", sa.String(100), nullable=True),
        sa.Column("college", sa.String(150), nullable=True),
        sa.Column("draft_year", sa.Integer, nullable=True),
        sa.Column("draft_round", sa.Integer, nullable=True),
        sa.Column("draft_pick", sa.Integer, nullable=True),
        sa.Column("sport", sa.String(20), nullable=False, server_default="nba"),
        sa.Column(
            "bdl_fetched_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("nba_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_players_bdl_id", "players", ["bdl_id"], unique=True)
    op.create_index("ix_players_nba_id", "players", ["nba_id"], unique=True)
    op.create_index("ix_players_last_name", "players", ["last_name"])

    # ── player_team_history ───────────────────────────────────────────────────
    op.create_table(
        "player_team_history",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "player_id",
            sa.Integer,
            sa.ForeignKey("players.id"),
            nullable=False,
        ),
        sa.Column(
            "team_id",
            sa.Integer,
            sa.ForeignKey("teams.id"),
            nullable=False,
        ),
        sa.Column("season", sa.Integer, nullable=False),
        # "regular" | "playoffs" | "two_way" | "g_league"
        sa.Column(
            "season_type", sa.String(20), nullable=False, server_default="regular"
        ),
        sa.Column(
            "is_primary_team", sa.Boolean, nullable=False, server_default="true"
        ),
        sa.Column("games_played", sa.Integer, nullable=True),
        # "bdl_roster" | "nba_api_career" | "manual"
        sa.Column("source", sa.String(30), nullable=False),
        sa.Column("source_detail", sa.Text, nullable=True),
        sa.Column("confirmed", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "player_id", "team_id", "season", "season_type",
            name="uq_player_team_season_type",
        ),
    )
    op.create_index(
        "ix_player_team_history_player_id", "player_team_history", ["player_id"]
    )
    op.create_index(
        "ix_player_team_history_team_season",
        "player_team_history",
        ["team_id", "season"],
    )

    # ── player_season_stats ───────────────────────────────────────────────────
    op.create_table(
        "player_season_stats",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "player_id",
            sa.Integer,
            sa.ForeignKey("players.id"),
            nullable=False,
        ),
        sa.Column(
            "team_id",
            sa.Integer,
            sa.ForeignKey("teams.id"),
            nullable=False,
        ),
        sa.Column("season", sa.Integer, nullable=False),
        # "regular" | "playoffs"
        sa.Column(
            "season_type", sa.String(20), nullable=False, server_default="regular"
        ),
        # Todos los stats son nullable: NULL = no disponible en la fuente
        sa.Column("games_played", sa.Integer, nullable=True),
        sa.Column("games_started", sa.Integer, nullable=True),
        sa.Column("min_per_game", sa.Float, nullable=True),
        sa.Column("pts_per_game", sa.Float, nullable=True),
        sa.Column("ast_per_game", sa.Float, nullable=True),
        sa.Column("reb_per_game", sa.Float, nullable=True),
        sa.Column("stl_per_game", sa.Float, nullable=True),
        sa.Column("blk_per_game", sa.Float, nullable=True),
        sa.Column("tov_per_game", sa.Float, nullable=True),
        sa.Column("fg_pct", sa.Float, nullable=True),
        sa.Column("fg3_pct", sa.Float, nullable=True),
        sa.Column("ft_pct", sa.Float, nullable=True),
        sa.Column("source", sa.String(30), nullable=False, server_default="nba_api"),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "player_id", "team_id", "season", "season_type",
            name="uq_player_stats_season",
        ),
    )
    op.create_index(
        "ix_player_season_stats_player_id", "player_season_stats", ["player_id"]
    )

    # ── player_game_logs ──────────────────────────────────────────────────────
    op.create_table(
        "player_game_logs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "player_id",
            sa.Integer,
            sa.ForeignKey("players.id"),
            nullable=False,
        ),
        # Nullable — puede no coincidir con un partido en nuestra BD
        sa.Column(
            "game_id",
            sa.Integer,
            sa.ForeignKey("games.id"),
            nullable=True,
        ),
        sa.Column("game_date", sa.Date, nullable=False),
        # String original de nba_api, ej. "MIA vs BOS" o "MIA @ BOS"
        sa.Column("matchup", sa.String(30), nullable=False),
        sa.Column("home_team_abbr", sa.String(10), nullable=True),
        sa.Column("away_team_abbr", sa.String(10), nullable=True),
        sa.Column("season", sa.Integer, nullable=False),
        # "regular" | "playoffs"
        sa.Column(
            "season_type", sa.String(20), nullable=False, server_default="regular"
        ),
        sa.Column("wl", sa.String(1), nullable=True),  # "W" | "L"
        sa.Column("min_played", sa.Float, nullable=True),
        sa.Column("pts", sa.Float, nullable=True),
        sa.Column("ast", sa.Float, nullable=True),
        sa.Column("reb", sa.Float, nullable=True),
        sa.Column("stl", sa.Float, nullable=True),
        sa.Column("blk", sa.Float, nullable=True),
        sa.Column("tov", sa.Float, nullable=True),
        sa.Column("fg_pct", sa.Float, nullable=True),
        sa.Column("fg3_pct", sa.Float, nullable=True),
        sa.Column("plus_minus", sa.Float, nullable=True),
        sa.Column("source", sa.String(30), nullable=False, server_default="nba_api"),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "player_id", "game_date", "matchup",
            name="uq_player_game_log",
        ),
    )
    op.create_index(
        "ix_player_game_logs_player_id", "player_game_logs", ["player_id"]
    )
    op.create_index(
        "ix_player_game_logs_game_date", "player_game_logs", ["game_date"]
    )

    # ── player_availability ───────────────────────────────────────────────────
    op.create_table(
        "player_availability",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "player_id",
            sa.Integer,
            sa.ForeignKey("players.id"),
            nullable=False,
        ),
        # Nullable — disponibilidad puede reportarse sin saber el partido exacto
        sa.Column(
            "game_id",
            sa.Integer,
            sa.ForeignKey("games.id"),
            nullable=True,
        ),
        # "available" | "questionable" | "doubtful" | "out" | "unknown"
        sa.Column("status", sa.String(20), nullable=False, server_default="unknown"),
        # Texto exacto de la fuente, sin modificar
        sa.Column("injury_description", sa.Text, nullable=True),
        # Nombre de la fuente (ej. "bdl_all_star", "manual")
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("report_date", sa.Date, nullable=True),
        sa.Column(
            "captured_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        # True si el sync posterior falló y este registro puede estar desactualizado
        sa.Column("is_stale", sa.Boolean, nullable=False, server_default="false"),
    )
    op.create_index(
        "ix_player_availability_player_id", "player_availability", ["player_id"]
    )
    op.create_index(
        "ix_player_availability_game_id", "player_availability", ["game_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_player_availability_game_id", table_name="player_availability")
    op.drop_index("ix_player_availability_player_id", table_name="player_availability")
    op.drop_table("player_availability")

    op.drop_index("ix_player_game_logs_game_date", table_name="player_game_logs")
    op.drop_index("ix_player_game_logs_player_id", table_name="player_game_logs")
    op.drop_table("player_game_logs")

    op.drop_index(
        "ix_player_season_stats_player_id", table_name="player_season_stats"
    )
    op.drop_table("player_season_stats")

    op.drop_index(
        "ix_player_team_history_team_season", table_name="player_team_history"
    )
    op.drop_index(
        "ix_player_team_history_player_id", table_name="player_team_history"
    )
    op.drop_table("player_team_history")

    op.drop_index("ix_players_last_name", table_name="players")
    op.drop_index("ix_players_nba_id", table_name="players")
    op.drop_index("ix_players_bdl_id", table_name="players")
    op.drop_table("players")
