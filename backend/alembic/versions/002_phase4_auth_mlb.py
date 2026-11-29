"""Phase 4 — Auth (users table) + MLB (sport column on teams/games)

Revision ID: 002
Revises: 001
Create Date: 2026-11-21
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── users ─────────────────────────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(200), nullable=False),
        sa.Column("is_active", sa.Boolean, server_default="true", nullable=False),
        sa.Column("role", sa.String(20), server_default="user", nullable=False),
        sa.Column("subscription_tier", sa.String(20), server_default="free", nullable=False),
        sa.Column("subscription_expires_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # ── teams: add sport column ───────────────────────────────────────────────
    op.add_column(
        "teams",
        sa.Column("sport", sa.String(20), server_default="nba", nullable=False),
    )
    op.create_index("ix_teams_sport", "teams", ["sport"])

    # ── games: add sport column ───────────────────────────────────────────────
    op.add_column(
        "games",
        sa.Column("sport", sa.String(20), server_default="nba", nullable=False),
    )
    op.create_index("ix_games_sport", "games", ["sport"])


def downgrade() -> None:
    op.drop_index("ix_games_sport", table_name="games")
    op.drop_column("games", "sport")

    op.drop_index("ix_teams_sport", table_name="teams")
    op.drop_column("teams", "sport")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
