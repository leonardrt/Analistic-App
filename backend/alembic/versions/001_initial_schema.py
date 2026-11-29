"""Initial schema — teams, games, elo, predictions, odds, logs

Revision ID: 001
Revises:
Create Date: 2026-11-09
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── teams ────────────────────────────────────────────────────────────────
    op.create_table(
        "teams",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("bdl_id", sa.Integer, unique=True, nullable=True),
        sa.Column("nba_id", sa.Integer, unique=True, nullable=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("abbreviation", sa.String(10), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("conference", sa.String(20)),
        sa.Column("division", sa.String(50)),
        sa.Column(
            "external_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
        ),
    )

    # ── games ─────────────────────────────────────────────────────────────────
    op.create_table(
        "games",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("bdl_id", sa.Integer, unique=True, nullable=True),
        sa.Column("external_source", sa.String(50)),
        sa.Column("home_team_id", sa.Integer, sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("away_team_id", sa.Integer, sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="scheduled"),
        sa.Column("home_score", sa.Integer),
        sa.Column("away_score", sa.Integer),
        sa.Column("season", sa.Integer, nullable=False),
        sa.Column("season_type", sa.String(20), server_default="regular"),
        sa.Column("arena", sa.String(150)),
        sa.Column("is_demo", sa.Boolean, server_default="false"),
        sa.Column("raw_response", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
        ),
    )
    op.create_index("ix_games_scheduled_at", "games", ["scheduled_at"])
    op.create_index("ix_games_season", "games", ["season"])
    op.create_index("ix_games_status", "games", ["status"])

    # ── team_elo ──────────────────────────────────────────────────────────────
    op.create_table(
        "team_elo",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("team_id", sa.Integer, sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("season", sa.Integer, nullable=False),
        sa.Column("elo", sa.Float, server_default="1500.0", nullable=False),
        sa.Column("games_played", sa.Integer, server_default="0"),
        sa.Column("last_game_id", sa.Integer, sa.ForeignKey("games.id")),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
        ),
        sa.UniqueConstraint("team_id", "season", name="uq_team_elo_season"),
    )

    # ── predictions ───────────────────────────────────────────────────────────
    op.create_table(
        "predictions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("game_id", sa.Integer, sa.ForeignKey("games.id"), nullable=False),
        sa.Column("model_version", sa.String(50), nullable=False),
        sa.Column("home_win_prob", sa.Float),
        sa.Column("away_win_prob", sa.Float),
        sa.Column("confidence", sa.String(20)),
        sa.Column("data_quality", sa.String(20), server_default="ok"),
        sa.Column("features_snapshot", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column("is_demo", sa.Boolean, server_default="false"),
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column("brier_score", sa.Float),
        sa.Column("previous_prediction_id", sa.Integer, sa.ForeignKey("predictions.id")),
        sa.Column("change_reason", sa.Text),
    )
    op.create_index("ix_predictions_game_id", "predictions", ["game_id"])
    op.create_index("ix_predictions_issued_at", "predictions", ["issued_at"])

    # ── odds ──────────────────────────────────────────────────────────────────
    op.create_table(
        "odds",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("game_id", sa.Integer, sa.ForeignKey("games.id"), nullable=False),
        sa.Column("bookmaker", sa.String(100), nullable=False),
        sa.Column("market", sa.String(50), server_default="h2h"),
        sa.Column("home_odds", sa.Float),
        sa.Column("away_odds", sa.Float),
        sa.Column("draw_odds", sa.Float),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.UniqueConstraint(
            "game_id", "bookmaker", "market", "observed_at", name="uq_odds_snapshot"
        ),
    )
    op.create_index("ix_odds_game_id", "odds", ["game_id"])

    # ── data_source_logs ──────────────────────────────────────────────────────
    op.create_table(
        "data_source_logs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("endpoint", sa.String(200)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("records_fetched", sa.Integer, server_default="0"),
        sa.Column("error_detail", sa.Text),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column("response_ms", sa.Integer),
    )
    op.create_index("ix_data_source_logs_provider", "data_source_logs", ["provider"])
    op.create_index("ix_data_source_logs_requested_at", "data_source_logs", ["requested_at"])


def downgrade() -> None:
    op.drop_table("data_source_logs")
    op.drop_table("odds")
    op.drop_table("predictions")
    op.drop_table("team_elo")
    op.drop_table("games")
    op.drop_table("teams")
