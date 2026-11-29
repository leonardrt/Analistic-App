"""Phase 5 — Soccer/NFL + draw_prob on predictions + alerts tables

Revision ID: 003
Revises: 002
Create Date: 2026-11-21
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── predictions: add draw_prob (nullable — only soccer) ───────────────────
    op.add_column(
        "predictions",
        sa.Column("draw_prob", sa.Float, nullable=True),
    )

    # ── alert_preferences ─────────────────────────────────────────────────────
    op.create_table(
        "alert_preferences",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("sport", sa.String(20), server_default="all", nullable=False),
        sa.Column("min_confidence", sa.String(20), server_default="high", nullable=False),
        sa.Column("min_ev", sa.Float, nullable=True),
        sa.Column("active", sa.Boolean, server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_alert_preferences_user_id", "alert_preferences", ["user_id"])

    # ── pending_alerts ────────────────────────────────────────────────────────
    op.create_table(
        "pending_alerts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "preference_id",
            sa.Integer,
            sa.ForeignKey("alert_preferences.id"),
            nullable=False,
        ),
        sa.Column("game_id", sa.Integer, sa.ForeignKey("games.id"), nullable=False),
        sa.Column(
            "prediction_id", sa.Integer, sa.ForeignKey("predictions.id"), nullable=False
        ),
        sa.Column("alert_reason", sa.String(50), nullable=False),
        sa.Column("summary", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_pending_alerts_preference_id", "pending_alerts", ["preference_id"])
    op.create_index("ix_pending_alerts_game_id", "pending_alerts", ["game_id"])


def downgrade() -> None:
    op.drop_index("ix_pending_alerts_game_id", table_name="pending_alerts")
    op.drop_index("ix_pending_alerts_preference_id", table_name="pending_alerts")
    op.drop_table("pending_alerts")

    op.drop_index("ix_alert_preferences_user_id", table_name="alert_preferences")
    op.drop_table("alert_preferences")

    op.drop_column("predictions", "draw_prob")
