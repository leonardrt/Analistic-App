"""
Tests de accuracy_stats y del endpoint GET /api/v1/validation/accuracy.

Cubre:
  - Sin datos: devuelve totales en cero, sin error.
  - Con predicciones resueltas: accuracy y brier calculados correctamente.
  - Desglose by_confidence funciona.
  - Calibración agrupa correctamente.
  - Endpoint HTTP devuelve 200 con esquema correcto.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.engine.validation import accuracy_stats
from app.models.game import Game
from app.models.prediction import Prediction
from app.models.team import Team


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _make_team(db, n: int) -> Team:
    team = Team(
        bdl_id=n,
        name=f"Team{n}",
        full_name=f"City Team{n}",
        abbreviation=f"T{n:02d}",
        city=f"City{n}",
        conference="East",
        division="Atlantic",
    )
    db.add(team)
    db.flush()
    return team


def _make_game(
    db,
    home: Team,
    away: Team,
    home_score: int,
    away_score: int,
    season: int = 2026,
) -> Game:
    game = Game(
        home_team_id=home.id,
        away_team_id=away.id,
        scheduled_at=datetime(2026, 11, 1, 20, 0, tzinfo=timezone.utc),
        status="final",
        home_score=home_score,
        away_score=away_score,
        season=season,
    )
    db.add(game)
    db.flush()
    return game


def _make_pred(
    db,
    game: Game,
    home_win_prob: float,
    confidence: str = "medium",
) -> Prediction:
    home_won = game.home_score > game.away_score
    actual = 1.0 if home_won else 0.0
    brier = (home_win_prob - actual) ** 2

    pred = Prediction(
        game_id=game.id,
        model_version="elo_v1",
        home_win_prob=home_win_prob,
        away_win_prob=round(1.0 - home_win_prob, 4),
        confidence=confidence,
        data_quality="ok",
        brier_score=round(brier, 4),
        issued_at=datetime.now(timezone.utc),
    )
    db.add(pred)
    db.flush()
    return pred


# ─────────────────────────────────────────────────────────────────────────────
# accuracy_stats — sin datos
# ─────────────────────────────────────────────────────────────────────────────


def test_accuracy_stats_empty_db(db):
    stats = accuracy_stats(db)
    assert stats.total_resolved == 0
    assert stats.correct_predictions == 0
    assert stats.accuracy is None
    assert stats.mean_brier is None
    assert stats.calibration == []


def test_accuracy_stats_no_resolved_predictions(db):
    t1 = _make_team(db, 101)
    t2 = _make_team(db, 102)
    game = _make_game(db, t1, t2, 100, 90)

    # Predicción sin brier_score (juego aún no resuelto)
    pred = Prediction(
        game_id=game.id,
        model_version="elo_v1",
        home_win_prob=0.65,
        away_win_prob=0.35,
        confidence="high",
        data_quality="ok",
        brier_score=None,
        issued_at=datetime.now(timezone.utc),
    )
    db.add(pred)
    db.flush()

    stats = accuracy_stats(db)
    assert stats.total_resolved == 0


# ─────────────────────────────────────────────────────────────────────────────
# accuracy_stats — con datos
# ─────────────────────────────────────────────────────────────────────────────


def test_accuracy_stats_perfect_model(db):
    """Modelo que siempre acierta: accuracy=1.0, brier bajo."""
    t1 = _make_team(db, 201)
    t2 = _make_team(db, 202)

    # Home wins → predecimos p=0.70 (correcto)
    g1 = _make_game(db, t1, t2, 110, 100)
    _make_pred(db, g1, 0.70, confidence="high")

    # Home wins → predecimos p=0.65 (correcto)
    g2 = _make_game(db, t1, t2, 105, 95)
    _make_pred(db, g2, 0.65, confidence="medium")

    stats = accuracy_stats(db, season=2026)
    assert stats.total_resolved == 2
    assert stats.correct_predictions == 2
    assert stats.accuracy == 1.0


def test_accuracy_stats_wrong_prediction(db):
    """Predicción incorrecta: p=0.70 home gana, pero away ganó."""
    t1 = _make_team(db, 301)
    t2 = _make_team(db, 302)

    g1 = _make_game(db, t1, t2, 90, 100)   # away wins
    _make_pred(db, g1, 0.70, confidence="high")   # predice local → incorrecto

    stats = accuracy_stats(db, season=2026)
    assert stats.total_resolved == 1
    assert stats.correct_predictions == 0
    assert stats.accuracy == 0.0


def test_accuracy_stats_mixed(db):
    """2 correctas de 4."""
    t1 = _make_team(db, 401)
    t2 = _make_team(db, 402)

    g1 = _make_game(db, t1, t2, 110, 100)  # home wins
    _make_pred(db, g1, 0.70)  # correcto

    g2 = _make_game(db, t1, t2, 100, 110)  # away wins
    _make_pred(db, g2, 0.70)  # incorrecto (predice home)

    g3 = _make_game(db, t1, t2, 105, 95)   # home wins
    _make_pred(db, g3, 0.60)  # correcto

    g4 = _make_game(db, t1, t2, 95, 105)   # away wins
    _make_pred(db, g4, 0.60)  # incorrecto

    stats = accuracy_stats(db, season=2026)
    assert stats.total_resolved == 4
    assert stats.correct_predictions == 2
    assert stats.accuracy == 0.5


def test_accuracy_stats_brier_score(db):
    """Brier score calculado correctamente."""
    t1 = _make_team(db, 501)
    t2 = _make_team(db, 502)

    # p=0.70, home wins → brier = (0.70-1)^2 = 0.09
    g1 = _make_game(db, t1, t2, 110, 100)
    _make_pred(db, g1, 0.70)

    stats = accuracy_stats(db, season=2026)
    assert stats.mean_brier == pytest.approx(0.09, abs=0.001)


def test_accuracy_stats_by_confidence(db):
    t1 = _make_team(db, 601)
    t2 = _make_team(db, 602)

    g1 = _make_game(db, t1, t2, 110, 100)  # home wins
    _make_pred(db, g1, 0.80, confidence="high")   # correcto

    g2 = _make_game(db, t1, t2, 100, 110)  # away wins
    _make_pred(db, g2, 0.55, confidence="low")    # incorrecto

    stats = accuracy_stats(db, season=2026)
    assert stats.by_confidence["high"].total == 1
    assert stats.by_confidence["high"].correct == 1
    assert stats.by_confidence["high"].accuracy == 1.0
    assert stats.by_confidence["low"].total == 1
    assert stats.by_confidence["low"].correct == 0
    assert stats.by_confidence["low"].accuracy == 0.0


def test_accuracy_stats_calibration_buckets(db):
    """Predicciones en bucket 0.65-0.70, todas correctas → win_rate=1.0."""
    t1 = _make_team(db, 701)
    t2 = _make_team(db, 702)

    for _ in range(3):
        g = _make_game(db, t1, t2, 110, 100)  # home wins
        _make_pred(db, g, 0.67)  # en bucket 0.65-0.70

    stats = accuracy_stats(db, season=2026)
    bucket = next((b for b in stats.calibration if "0.65" in b.bucket), None)
    assert bucket is not None
    assert bucket.n == 3
    assert bucket.actual_win_rate == 1.0


def test_accuracy_stats_season_filter(db):
    """Filtrar por temporada excluye predicciones de otras temporadas."""
    t1 = _make_team(db, 801)
    t2 = _make_team(db, 802)

    g_2026 = _make_game(db, t1, t2, 110, 100, season=2026)
    _make_pred(db, g_2026, 0.70)

    g_2025 = _make_game(db, t1, t2, 105, 95, season=2025)
    _make_pred(db, g_2025, 0.65)

    stats_2026 = accuracy_stats(db, season=2026)
    stats_2025 = accuracy_stats(db, season=2025)
    stats_all = accuracy_stats(db, season=None)

    assert stats_2026.total_resolved == 1
    assert stats_2025.total_resolved == 1
    assert stats_all.total_resolved == 2


# ─────────────────────────────────────────────────────────────────────────────
# Endpoint HTTP
# ─────────────────────────────────────────────────────────────────────────────


def test_validation_endpoint_empty_db(client):
    resp = client.get("/api/v1/validation/accuracy")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_resolved"] == 0
    assert data["accuracy"] is None
    assert data["mean_brier"] is None
    assert "brier_reference" in data
    assert "by_confidence" in data
    assert "calibration" in data
    assert "generated_at" in data


def test_validation_endpoint_schema(client, db):
    t1 = _make_team(db, 901)
    t2 = _make_team(db, 902)
    g = _make_game(db, t1, t2, 110, 100)
    _make_pred(db, g, 0.70)

    resp = client.get("/api/v1/validation/accuracy")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_resolved"] == 1
    assert data["correct_predictions"] == 1
    assert data["accuracy"] == 1.0
    assert data["mean_brier"] == pytest.approx(0.09, abs=0.001)
    assert isinstance(data["calibration"], list)
    assert isinstance(data["brier_reference"], dict)
    assert "perfect" in data["brier_reference"]
    assert "coin_flip" in data["brier_reference"]


def test_validation_endpoint_season_param(client, db):
    t1 = _make_team(db, 1001)
    t2 = _make_team(db, 1002)
    g = _make_game(db, t1, t2, 110, 100, season=2025)
    _make_pred(db, g, 0.60)

    resp = client.get("/api/v1/validation/accuracy?season=2025")
    assert resp.status_code == 200
    assert resp.json()["total_resolved"] == 1

    resp2 = client.get("/api/v1/validation/accuracy?season=2024")
    assert resp2.status_code == 200
    assert resp2.json()["total_resolved"] == 0
