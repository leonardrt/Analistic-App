"""
Tests de autenticación — registro, login, perfil, casos de error.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


# ─────────────────────────────────────────────────────────────────────────────
# Registro
# ─────────────────────────────────────────────────────────────────────────────


def test_register_success(client: TestClient):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "user@example.com", "password": "secret123"},
    )
    assert r.status_code == 201
    data = r.json()
    assert data["email"] == "user@example.com"
    assert data["subscription_tier"] == "free"
    assert data["role"] == "user"
    assert "password" not in data
    assert "password_hash" not in data


def test_register_duplicate_email(client: TestClient):
    payload = {"email": "dup@example.com", "password": "secret123"}
    client.post("/api/v1/auth/register", json=payload)
    r = client.post("/api/v1/auth/register", json=payload)
    assert r.status_code == 409


def test_register_invalid_email(client: TestClient):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": "secret123"},
    )
    assert r.status_code == 422


def test_register_short_password(client: TestClient):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "short@example.com", "password": "abc"},
    )
    assert r.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# Login
# ─────────────────────────────────────────────────────────────────────────────


def test_login_success(client: TestClient):
    client.post(
        "/api/v1/auth/register",
        json={"email": "login@example.com", "password": "mypassword"},
    )
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "mypassword"},
    )
    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["subscription_tier"] == "free"


def test_login_wrong_password(client: TestClient):
    client.post(
        "/api/v1/auth/register",
        json={"email": "wrongpw@example.com", "password": "correct"},
    )
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "wrongpw@example.com", "password": "wrong"},
    )
    assert r.status_code == 401


def test_login_unknown_email(client: TestClient):
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "whatever"},
    )
    assert r.status_code == 401


# ─────────────────────────────────────────────────────────────────────────────
# /me
# ─────────────────────────────────────────────────────────────────────────────


def test_me_authenticated(client: TestClient):
    client.post(
        "/api/v1/auth/register",
        json={"email": "me@example.com", "password": "mypassword"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "me@example.com", "password": "mypassword"},
    )
    token = login.json()["access_token"]

    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == "me@example.com"


def test_me_unauthenticated(client: TestClient):
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401


def test_me_invalid_token(client: TestClient):
    r = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer notavalidtoken"},
    )
    assert r.status_code == 401


# ─────────────────────────────────────────────────────────────────────────────
# Security helpers (unit)
# ─────────────────────────────────────────────────────────────────────────────


def test_password_hash_roundtrip():
    from app.core.security import hash_password, verify_password

    hashed = hash_password("mypassword")
    assert hashed != "mypassword"
    assert verify_password("mypassword", hashed)
    assert not verify_password("wrong", hashed)


def test_jwt_roundtrip():
    from app.core.security import create_access_token, decode_access_token

    token = create_access_token(user_id=42)
    assert isinstance(token, str)
    decoded = decode_access_token(token)
    assert decoded == 42


def test_jwt_invalid_token():
    from app.core.security import decode_access_token

    result = decode_access_token("garbage.token.here")
    assert result is None
