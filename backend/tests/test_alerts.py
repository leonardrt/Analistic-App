"""
Tests del sistema de alertas: engine, API endpoints.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.engine.alert_engine import check_and_queue_alerts, CONFIDENCE_ORDER
from app.engine import soccer_elo


# ─────────────────────────────────────────────────────────────────────────────
# Alert engine — unit tests (sin BD)
# ─────────────────────────────────────────────────────────────────────────────


def test_confidence_order():
    assert CONFIDENCE_ORDER["low"] < CONFIDENCE_ORDER["medium"]
    assert CONFIDENCE_ORDER["medium"] < CONFIDENCE_ORDER["high"]


# ─────────────────────────────────────────────────────────────────────────────
# Alert API — integration tests
# ─────────────────────────────────────────────────────────────────────────────


def _register_and_login(client: TestClient, email: str = "alerts@test.com") -> str:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123"},
    )
    r = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    return r.json()["access_token"]


def test_list_preferences_empty(client: TestClient):
    token = _register_and_login(client, "pref_empty@test.com")
    r = client.get(
        "/api/v1/alerts/preferences",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    assert r.json() == []


def test_create_preference_success(client: TestClient):
    token = _register_and_login(client, "pref_create@test.com")
    r = client.post(
        "/api/v1/alerts/preferences",
        json={"sport": "nba", "min_confidence": "high"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 201
    data = r.json()
    assert data["sport"] == "nba"
    assert data["min_confidence"] == "high"
    assert data["active"] is True


def test_create_preference_invalid_sport(client: TestClient):
    token = _register_and_login(client, "pref_bad@test.com")
    r = client.post(
        "/api/v1/alerts/preferences",
        json={"sport": "baseball", "min_confidence": "high"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 422


def test_create_preference_invalid_confidence(client: TestClient):
    token = _register_and_login(client, "pref_bad2@test.com")
    r = client.post(
        "/api/v1/alerts/preferences",
        json={"sport": "nba", "min_confidence": "extreme"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 422


def test_delete_preference(client: TestClient):
    token = _register_and_login(client, "pref_del@test.com")
    # Create
    create = client.post(
        "/api/v1/alerts/preferences",
        json={"sport": "mlb", "min_confidence": "medium"},
        headers={"Authorization": f"Bearer {token}"},
    )
    pref_id = create.json()["id"]

    # Delete
    r = client.delete(
        f"/api/v1/alerts/preferences/{pref_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 204

    # List should be empty now
    r = client.get(
        "/api/v1/alerts/preferences",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.json() == []


def test_delete_preference_not_found(client: TestClient):
    token = _register_and_login(client, "pref_notfound@test.com")
    r = client.delete(
        "/api/v1/alerts/preferences/99999",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 404


def test_list_pending_empty(client: TestClient):
    token = _register_and_login(client, "pending_empty@test.com")
    r = client.get(
        "/api/v1/alerts/pending",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    assert r.json() == []


def test_preferences_require_auth(client: TestClient):
    r = client.get("/api/v1/alerts/preferences")
    assert r.status_code == 401

    r = client.post(
        "/api/v1/alerts/preferences",
        json={"sport": "nba", "min_confidence": "high"},
    )
    assert r.status_code == 401


def test_multiple_preferences_different_sports(client: TestClient):
    token = _register_and_login(client, "multi_sport@test.com")

    for sport in ["nba", "soccer", "nfl"]:
        r = client.post(
            "/api/v1/alerts/preferences",
            json={"sport": sport, "min_confidence": "high"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 201

    r = client.get(
        "/api/v1/alerts/preferences",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert len(r.json()) == 3
