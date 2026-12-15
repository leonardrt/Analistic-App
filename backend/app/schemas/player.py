from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


# ─────────────────────────────────────────────────────────────────────────────
# Sub-schemas
# ─────────────────────────────────────────────────────────────────────────────

class TeamBriefOut(BaseModel):
    id: int
    abbreviation: str
    full_name: str
    city: str
    model_config = ConfigDict(from_attributes=True)


class SeasonStatsOut(BaseModel):
    season: int
    season_type: str
    team_id: int
    team_abbr: Optional[str] = None
    games_played: Optional[int] = None
    games_started: Optional[int] = None
    min_per_game: Optional[float] = None
    pts_per_game: Optional[float] = None
    ast_per_game: Optional[float] = None
    reb_per_game: Optional[float] = None
    stl_per_game: Optional[float] = None
    blk_per_game: Optional[float] = None
    tov_per_game: Optional[float] = None
    fg_pct: Optional[float] = None
    fg3_pct: Optional[float] = None
    ft_pct: Optional[float] = None
    source: str
    fetched_at: datetime

    @classmethod
    def from_orm(cls, s) -> "SeasonStatsOut":
        return cls(
            season=s.season,
            season_type=s.season_type,
            team_id=s.team_id,
            team_abbr=s.team.abbreviation if s.team else None,
            games_played=s.games_played,
            games_started=s.games_started,
            min_per_game=s.min_per_game,
            pts_per_game=s.pts_per_game,
            ast_per_game=s.ast_per_game,
            reb_per_game=s.reb_per_game,
            stl_per_game=s.stl_per_game,
            blk_per_game=s.blk_per_game,
            tov_per_game=s.tov_per_game,
            fg_pct=s.fg_pct,
            fg3_pct=s.fg3_pct,
            ft_pct=s.ft_pct,
            source=s.source,
            fetched_at=s.fetched_at,
        )


class TeamHistoryOut(BaseModel):
    season: int
    season_type: str
    team_id: int
    team_abbr: Optional[str] = None
    team_full_name: Optional[str] = None
    is_primary_team: bool
    source: str
    confirmed: bool
    created_at: datetime

    @classmethod
    def from_orm(cls, h) -> "TeamHistoryOut":
        return cls(
            season=h.season,
            season_type=h.season_type,
            team_id=h.team_id,
            team_abbr=h.team.abbreviation if h.team else None,
            team_full_name=h.team.full_name if h.team else None,
            is_primary_team=h.is_primary_team,
            source=h.source,
            confirmed=h.confirmed,
            created_at=h.created_at,
        )


class AvailabilityOut(BaseModel):
    status: str
    injury_description: Optional[str] = None
    source: str
    report_date: Optional[datetime] = None
    captured_at: datetime
    is_stale: bool


# ─────────────────────────────────────────────────────────────────────────────
# List item (roster view)
# ─────────────────────────────────────────────────────────────────────────────

class PlayerListItem(BaseModel):
    id: int
    bdl_id: int
    nba_id: Optional[int] = None
    id_verified: bool
    first_name: str
    last_name: str
    position: Optional[str] = None
    jersey_number: Optional[str] = None
    # Stats for the requested season (None if no stats available)
    current_season_stats: Optional[SeasonStatsOut] = None
    # Latest availability
    availability: Optional[AvailabilityOut] = None
    # Current team abbreviation (from team history)
    current_team_abbr: Optional[str] = None

    @classmethod
    def from_orm_with_avail(cls, player, avail_orm, season: int | None) -> "PlayerListItem":
        # Find stats for the requested season
        current_stats = None
        if season and player.season_stats:
            matching = [
                s for s in player.season_stats
                if s.season == season and s.season_type == "regular"
            ]
            if matching:
                current_stats = SeasonStatsOut.from_orm(matching[0])

        # Current team from team_histories
        current_team_abbr = None
        if player.team_histories:
            # Most recent season
            latest = max(player.team_histories, key=lambda h: h.season, default=None)
            if latest and latest.team:
                current_team_abbr = latest.team.abbreviation

        availability = None
        if avail_orm:
            availability = AvailabilityOut(
                status=avail_orm.status,
                injury_description=avail_orm.injury_description,
                source=avail_orm.source,
                report_date=avail_orm.report_date,
                captured_at=avail_orm.captured_at,
                is_stale=avail_orm.is_stale,
            )

        return cls(
            id=player.id,
            bdl_id=player.bdl_id,
            nba_id=player.nba_id,
            id_verified=player.id_verified,
            first_name=player.first_name,
            last_name=player.last_name,
            position=player.position,
            jersey_number=player.jersey_number,
            current_season_stats=current_stats,
            availability=availability,
            current_team_abbr=current_team_abbr,
        )


# ─────────────────────────────────────────────────────────────────────────────
# Full detail (profile page)
# ─────────────────────────────────────────────────────────────────────────────

class PlayerDetail(BaseModel):
    id: int
    bdl_id: int
    nba_id: Optional[int] = None
    id_verified: bool
    first_name: str
    last_name: str
    position: Optional[str] = None
    jersey_number: Optional[str] = None
    height_inches: Optional[float] = None
    weight_pounds: Optional[int] = None
    country: Optional[str] = None
    college: Optional[str] = None
    draft_year: Optional[int] = None
    draft_round: Optional[int] = None
    draft_pick: Optional[int] = None
    sport: str
    bdl_fetched_at: datetime
    nba_fetched_at: Optional[datetime] = None
    # Histórico de stats por temporada (ordenado por season desc)
    season_stats: list[SeasonStatsOut] = []
    # Historial de equipos (cronológico)
    team_history: list[TeamHistoryOut] = []
    # Disponibilidad más reciente
    availability: Optional[AvailabilityOut] = None
    # Nota de cobertura para el frontend
    coverage_note: str = "Historial basado en datos disponibles. Cobertura no garantizada."

    @classmethod
    def from_orm_full(cls, player, avail_orm) -> "PlayerDetail":
        stats = sorted(
            [SeasonStatsOut.from_orm(s) for s in player.season_stats],
            key=lambda s: (s.season, s.season_type),
            reverse=True,
        )
        history = sorted(
            [TeamHistoryOut.from_orm(h) for h in player.team_histories],
            key=lambda h: h.season,
            reverse=True,
        )
        availability = None
        if avail_orm:
            availability = AvailabilityOut(
                status=avail_orm.status,
                injury_description=avail_orm.injury_description,
                source=avail_orm.source,
                report_date=avail_orm.report_date,
                captured_at=avail_orm.captured_at,
                is_stale=avail_orm.is_stale,
            )
        return cls(
            id=player.id,
            bdl_id=player.bdl_id,
            nba_id=player.nba_id,
            id_verified=player.id_verified,
            first_name=player.first_name,
            last_name=player.last_name,
            position=player.position,
            jersey_number=player.jersey_number,
            height_inches=player.height_inches,
            weight_pounds=player.weight_pounds,
            country=player.country,
            college=player.college,
            draft_year=player.draft_year,
            draft_round=player.draft_round,
            draft_pick=player.draft_pick,
            sport=player.sport,
            bdl_fetched_at=player.bdl_fetched_at,
            nba_fetched_at=player.nba_fetched_at,
            season_stats=stats,
            team_history=history,
            availability=availability,
        )


# ─────────────────────────────────────────────────────────────────────────────
# Game roster endpoint
# ─────────────────────────────────────────────────────────────────────────────

class GameRosterOut(BaseModel):
    game_id: int
    home_team_abbr: str
    away_team_abbr: str
    season: int
    coverage_note: str
    home_roster: list[PlayerListItem]
    away_roster: list[PlayerListItem]
