"""
Tests de Phase 3: features extendidas, model_store y model_trainer.

Cubre:
  - GameFeatures.to_lr_vector() — dimensión y tipos correctos.
  - _recent_form — W% calculado correctamente, None con pocos partidos.
  - _is_back_to_back — detecta back-to-back correctamente.
  - model_store — save/load/delete ciclo completo.
  - model_trainer.train() — entrena con datos sintéticos.
  - predictor — usa lr_v1 cuando está disponible.
  - predictor — fallback a elo_v1 cuando lr_v1 no existe.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from app.engine.features import (
    GameFeatures,
    _is_back_to_back,
    _recent_form,
    build_features,
)
from app.engine.model_trainer import MIN_TRAIN_GAMES, train
from app.models.game import Game
from app.models.team import Team
from app.models.elo import TeamElo


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _team(db, n: int) -> Team:
    t = Team(
        bdl_id=n,
        name=f"Team{n}",
        full_name=f"City Team{n}",
        abbreviation=f"T{n:03d}",
        city=f"City{n}",
        conference="East",
        division="Atlantic",
    )
    db.add(t)
    db.flush()
    return t


def _game(
    db,
    home: Team,
    away: Team,
    days_ago: int,
    home_score: int = 110,
    away_score: int = 100,
    status: str = "final",
    season: int = 2026,
) -> Game:
    dt = datetime.now(timezone.utc) - timedelta(days=days_ago)
    g = Game(
        home_team_id=home.id,
        away_team_id=away.id,
        scheduled_at=dt,
        status=status,
        home_score=home_score if status == "final" else None,
        away_score=away_score if status == "final" else None,
        season=season,
    )
    db.add(g)
    db.flush()
    return g


def _elo(db, team: Team, elo_val: float = 1500.0, games: int = 20) -> TeamElo:
    rec = TeamElo(team_id=team.id, season=2026, elo=elo_val, games_played=games)
    db.add(rec)
    db.flush()
    return rec


# ─────────────────────────────────────────────────────────────────────────────
# GameFeatures.to_lr_vector()
# ─────────────────────────────────────────────────────────────────────────────


def test_to_lr_vector_dimension():
    f = GameFeatures(
        game_id=1,
        home_elo=1550.0, away_elo=1500.0,
        home_rest_days=2, away_rest_days=1,
        home_games_played=15, away_games_played=15,
        home_form=0.7, away_form=0.4,
        home_b2b=False, away_b2b=True,
    )
    vec = f.to_lr_vector()
    assert len(vec) == 6


def test_to_lr_vector_values():
    f = GameFeatures(
        game_id=1,
        home_elo=1600.0, away_elo=1500.0,
        home_rest_days=3, away_rest_days=1,
        home_games_played=20, away_games_played=20,
        home_form=0.8, away_form=0.3,
        home_b2b=True, away_b2b=False,
    )
    vec = f.to_lr_vector()
    assert vec[0] == 100.0           # elo_diff
    assert vec[1] == 2.0             # rest_diff (3-1)
    assert vec[2] == pytest.approx(0.8)   # home_form
    assert vec[3] == pytest.approx(0.3)   # away_form
    assert vec[4] == 1.0             # home_b2b
    assert vec[5] == 0.0             # away_b2b


def test_to_lr_vector_imputes_none():
    f = GameFeatures(
        game_id=1,
        home_elo=1500.0, away_elo=1500.0,
        home_rest_days=None, away_rest_days=None,
        home_games_played=5, away_games_played=5,
        home_form=None, away_form=None,
    )
    vec = f.to_lr_vector()
    assert vec[1] == 0.0             # rest_diff con imputación 3-3=0
    assert vec[2] == 0.5             # home_form imputado
    assert vec[3] == 0.5             # away_form imputado


# ─────────────────────────────────────────────────────────────────────────────
# _recent_form
# ─────────────────────────────────────────────────────────────────────────────


def test_recent_form_none_when_few_games(db):
    t1 = _team(db, 2001)
    t2 = _team(db, 2002)
    now = datetime.now(timezone.utc)

    # Solo 3 partidos (< FORM_MIN_GAMES=5) → None
    for i in range(1, 4):
        _game(db, t1, t2, days_ago=i)

    result = _recent_form(t1.id, now, db)
    assert result is None


def test_recent_form_all_wins(db):
    t1 = _team(db, 2003)
    t2 = _team(db, 2004)
    now = datetime.now(timezone.utc)

    # 7 victorias locales de t1 en casa
    for i in range(1, 8):
        _game(db, t1, t2, days_ago=i, home_score=110, away_score=100)

    form = _recent_form(t1.id, now, db)
    assert form == pytest.approx(1.0)


def test_recent_form_all_losses(db):
    t1 = _team(db, 2005)
    t2 = _team(db, 2006)
    now = datetime.now(timezone.utc)

    # 6 derrotas de t1 como visitante
    for i in range(1, 7):
        _game(db, t2, t1, days_ago=i, home_score=110, away_score=90)

    form = _recent_form(t1.id, now, db)
    assert form == pytest.approx(0.0)


def test_recent_form_mixed(db):
    t1 = _team(db, 2007)
    t2 = _team(db, 2008)
    now = datetime.now(timezone.utc)

    # 6 victorias, 4 derrotas → form=0.60
    for i in range(1, 7):   # victorias
        _game(db, t1, t2, days_ago=i, home_score=110, away_score=90)
    for i in range(7, 11):  # derrotas
        _game(db, t2, t1, days_ago=i, home_score=110, away_score=95)

    form = _recent_form(t1.id, now, db)
    assert form == pytest.approx(0.6)


# ─────────────────────────────────────────────────────────────────────────────
# _is_back_to_back
# ─────────────────────────────────────────────────────────────────────────────


def test_b2b_true_when_played_yesterday(db):
    t1 = _team(db, 3001)
    t2 = _team(db, 3002)
    now = datetime.now(timezone.utc)

    # Jugó hace 20 horas
    _game(db, t1, t2, days_ago=0, home_score=110, away_score=100)

    # Ajustar scheduled_at al del partido de "ayer"
    g = db.query(Game).filter_by(home_team_id=t1.id).first()
    g.scheduled_at = now - timedelta(hours=20)
    db.flush()

    result = _is_back_to_back(t1.id, now, db)
    assert result is True


def test_b2b_false_when_rested(db):
    t1 = _team(db, 3003)
    t2 = _team(db, 3004)
    now = datetime.now(timezone.utc)

    # Jugó hace 3 días (fuera de la ventana de 28h)
    _game(db, t1, t2, days_ago=3, home_score=110, away_score=100)

    result = _is_back_to_back(t1.id, now, db)
    assert result is False


def test_b2b_false_no_prior_games(db):
    t1 = _team(db, 3005)
    now = datetime.now(timezone.utc)
    result = _is_back_to_back(t1.id, now, db)
    assert result is False


# ─────────────────────────────────────────────────────────────────────────────
# build_features — incluye campos Phase 3
# ─────────────────────────────────────────────────────────────────────────────


def test_build_features_includes_form_and_b2b(db):
    t1 = _team(db, 4001)
    t2 = _team(db, 4002)
    _elo(db, t1, 1550.0, 15)
    _elo(db, t2, 1500.0, 15)

    # Partido programado para "ahora"
    now = datetime.now(timezone.utc)
    g = Game(
        home_team_id=t1.id,
        away_team_id=t2.id,
        scheduled_at=now,
        status="scheduled",
        season=2026,
    )
    db.add(g)
    db.flush()

    features = build_features(g.id, db)

    # home_form/away_form pueden ser None (pocos partidos previos en BD vacía)
    assert hasattr(features, "home_form")
    assert hasattr(features, "away_form")
    assert hasattr(features, "home_b2b")
    assert hasattr(features, "away_b2b")
    assert isinstance(features.home_b2b, bool)
    assert isinstance(features.away_b2b, bool)
    vec = features.to_lr_vector()
    assert len(vec) == 6


# ─────────────────────────────────────────────────────────────────────────────
# model_store
# ─────────────────────────────────────────────────────────────────────────────


def test_model_store_load_none_when_missing(tmp_path, monkeypatch):
    from app.engine import model_store
    monkeypatch.setattr(model_store, "MODEL_PATH", tmp_path / "lr_v1.joblib")
    assert model_store.load_model() is None


def test_model_store_save_and_load(tmp_path, monkeypatch):
    from app.engine import model_store
    from sklearn.linear_model import LogisticRegression

    monkeypatch.setattr(model_store, "MODEL_PATH", tmp_path / "lr_v1.joblib")
    monkeypatch.setattr(model_store, "MODEL_DIR", tmp_path)

    model = LogisticRegression()
    model.fit([[0], [1]], [0, 1])

    model_store.save_model(model)
    assert (tmp_path / "lr_v1.joblib").exists()

    loaded = model_store.load_model()
    assert loaded is not None
    assert loaded.predict([[0.5]]) is not None


def test_model_store_is_available(tmp_path, monkeypatch):
    from app.engine import model_store
    from sklearn.linear_model import LogisticRegression

    monkeypatch.setattr(model_store, "MODEL_PATH", tmp_path / "lr_v1.joblib")
    monkeypatch.setattr(model_store, "MODEL_DIR", tmp_path)

    assert not model_store.is_model_available()

    model = LogisticRegression()
    model.fit([[0], [1]], [0, 1])
    model_store.save_model(model)

    assert model_store.is_model_available()


# ─────────────────────────────────────────────────────────────────────────────
# model_trainer.train()
# ─────────────────────────────────────────────────────────────────────────────


def _populate_training_games(db, n: int = 60) -> tuple[Team, Team]:
    """Genera n partidos finalizados con ELO configurado."""
    t1 = _team(db, 5001)
    t2 = _team(db, 5002)
    _elo(db, t1, 1600.0, n)
    _elo(db, t2, 1400.0, n)

    for i in range(1, n + 1):
        # Alternamos ganador para datos variados
        h_score, a_score = (110, 90) if i % 3 != 0 else (95, 105)
        _game(db, t1, t2, days_ago=i, home_score=h_score, away_score=a_score)

    return t1, t2


def test_trainer_raises_with_insufficient_data(db):
    with pytest.raises(ValueError, match="insuficientes"):
        train(db)


def test_trainer_returns_model_and_metrics(db):
    _populate_training_games(db, n=60)
    model, metrics = train(db)

    assert model is not None
    assert metrics.n_samples >= MIN_TRAIN_GAMES
    assert 0.0 <= metrics.cv_accuracy <= 1.0
    assert 0.0 <= metrics.cv_brier <= 0.25
    assert len(metrics.feature_names) == 6


def test_trainer_model_can_predict(db):
    t1, t2 = _populate_training_games(db, n=60)
    model, _ = train(db)

    # El modelo debe poder predecir un vector de 6 features
    vec = [[100.0, 1.0, 0.6, 0.4, 0.0, 0.0]]
    probs = model.predict_proba(vec)
    assert probs.shape == (1, 2)
    assert 0.0 < probs[0][1] < 1.0


# ─────────────────────────────────────────────────────────────────────────────
# predictor — integración
# ─────────────────────────────────────────────────────────────────────────────


def test_predictor_uses_elo_fallback_when_no_lr(db, monkeypatch):
    """Sin modelo lr_v1, el predictor debe usar elo_v1."""
    from app.engine import model_store
    monkeypatch.setattr(model_store, "load_model", lambda: None)

    from app.engine.predictor import predict_game

    t1 = _team(db, 6001)
    t2 = _team(db, 6002)
    _elo(db, t1, 1550.0, 15)
    _elo(db, t2, 1480.0, 15)

    now = datetime.now(timezone.utc)
    g = Game(
        home_team_id=t1.id, away_team_id=t2.id,
        scheduled_at=now, status="scheduled", season=2026,
    )
    db.add(g)
    db.flush()

    pred = predict_game(g.id, db)
    assert pred.model_version == "elo_v1"
    assert pred.home_win_prob is not None


def test_predictor_uses_lr_when_model_available(db, monkeypatch, tmp_path):
    """Con modelo lr_v1 disponible, el predictor debe usarlo."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from app.engine import model_store

    # Crear un pipeline fake entrenado
    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("lr", LogisticRegression()),
    ])
    X = [[100.0, 1.0, 0.6, 0.4, 0.0, 0.0], [-50.0, -1.0, 0.4, 0.6, 1.0, 0.0]]
    y = [1, 0]
    pipeline.fit(X, y)

    monkeypatch.setattr(model_store, "load_model", lambda: pipeline)

    from app.engine.predictor import predict_game

    t1 = _team(db, 7001)
    t2 = _team(db, 7002)
    _elo(db, t1, 1600.0, 15)
    _elo(db, t2, 1450.0, 15)

    now = datetime.now(timezone.utc)
    g = Game(
        home_team_id=t1.id, away_team_id=t2.id,
        scheduled_at=now, status="scheduled", season=2026,
    )
    db.add(g)
    db.flush()

    pred = predict_game(g.id, db)
    assert pred.model_version == "lr_v1"
    assert pred.home_win_prob is not None


def test_predictor_snapshot_includes_phase3_fields(db, monkeypatch):
    """El snapshot debe incluir home_form, away_form, home_b2b, away_b2b."""
    from app.engine import model_store
    monkeypatch.setattr(model_store, "load_model", lambda: None)

    from app.engine.predictor import predict_game

    t1 = _team(db, 8001)
    t2 = _team(db, 8002)
    _elo(db, t1, 1550.0, 15)
    _elo(db, t2, 1500.0, 15)

    now = datetime.now(timezone.utc)
    g = Game(
        home_team_id=t1.id, away_team_id=t2.id,
        scheduled_at=now, status="scheduled", season=2026,
    )
    db.add(g)
    db.flush()

    pred = predict_game(g.id, db)
    snap = pred.features_snapshot
    assert "home_form" in snap
    assert "away_form" in snap
    assert "home_b2b" in snap
    assert "away_b2b" in snap
