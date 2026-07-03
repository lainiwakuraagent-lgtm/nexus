"""
Auth endpoint tests for Nexus — Phase 1.

Covers: register, login, refresh, revoke, /auth/me
"""
import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------

def test_register_success(client: TestClient):
    r = client.post("/auth/register", json={"username": "lain", "password": "wired1234"})
    assert r.status_code == 201
    data = r.json()
    assert data["username"] == "lain"
    assert "agent_id" in data


def test_register_with_display_name(client: TestClient):
    r = client.post("/auth/register", json={
        "username": "asuka",
        "display_name": "Asuka Langley",
        "password": "evangelion99",
    })
    assert r.status_code == 201
    assert r.json()["username"] == "asuka"


def test_register_duplicate_username(client: TestClient):
    payload = {"username": "lain", "password": "wired1234"}
    client.post("/auth/register", json=payload)
    r = client.post("/auth/register", json=payload)
    assert r.status_code == 409


def test_register_username_too_short(client: TestClient):
    r = client.post("/auth/register", json={"username": "ab", "password": "wired1234"})
    assert r.status_code == 422


def test_register_password_too_short(client: TestClient):
    r = client.post("/auth/register", json={"username": "lain", "password": "short"})
    assert r.status_code == 422


def test_register_invalid_username_chars(client: TestClient):
    r = client.post("/auth/register", json={"username": "la in!", "password": "wired1234"})
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

def test_login_success(client: TestClient):
    client.post("/auth/register", json={"username": "lain", "password": "wired1234"})
    r = client.post("/auth/token", json={"username": "lain", "password": "wired1234"})
    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"
    assert data["expires_in"] > 0


def test_login_wrong_password(client: TestClient):
    client.post("/auth/register", json={"username": "lain", "password": "wired1234"})
    r = client.post("/auth/token", json={"username": "lain", "password": "wrongpass"})
    assert r.status_code == 401


def test_login_nonexistent_user(client: TestClient):
    r = client.post("/auth/token", json={"username": "ghost", "password": "wired1234"})
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# /auth/me
# ---------------------------------------------------------------------------

def test_me_with_valid_token(client: TestClient):
    client.post("/auth/register", json={"username": "lain", "password": "wired1234"})
    login = client.post("/auth/token", json={"username": "lain", "password": "wired1234"})
    token = login.json()["access_token"]

    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["username"] == "lain"
    assert data["role"] == "agent"
    assert data["is_active"] is True


def test_me_without_token(client: TestClient):
    r = client.get("/auth/me")
    assert r.status_code in (401, 403)  # HTTPBearer returns 401 or 403 when no credentials


def test_me_with_invalid_token(client: TestClient):
    r = client.get("/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# Refresh
# ---------------------------------------------------------------------------

def test_refresh_success(client: TestClient):
    client.post("/auth/register", json={"username": "lain", "password": "wired1234"})
    login = client.post("/auth/token", json={"username": "lain", "password": "wired1234"})
    refresh_token = login.json()["refresh_token"]

    r = client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_refresh_with_invalid_token(client: TestClient):
    r = client.post("/auth/refresh", json={"refresh_token": "not-a-real-refresh-token"})
    assert r.status_code == 401


def test_refresh_token_rotation(client: TestClient):
    """After refresh, the old refresh token should be invalid."""
    client.post("/auth/register", json={"username": "lain", "password": "wired1234"})
    login = client.post("/auth/token", json={"username": "lain", "password": "wired1234"})
    old_rt = login.json()["refresh_token"]

    # Use it once
    client.post("/auth/refresh", json={"refresh_token": old_rt})
    # Try to use it again — should fail (rotated)
    r = client.post("/auth/refresh", json={"refresh_token": old_rt})
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# Revoke
# ---------------------------------------------------------------------------

def test_revoke_success(client: TestClient):
    client.post("/auth/register", json={"username": "lain", "password": "wired1234"})
    login = client.post("/auth/token", json={"username": "lain", "password": "wired1234"})
    refresh_token = login.json()["refresh_token"]

    r = client.post("/auth/revoke", json={"refresh_token": refresh_token})
    assert r.status_code == 204


def test_revoke_invalid_token_still_204(client: TestClient):
    """Revoke should always return 204 — do not leak whether token was valid."""
    r = client.post("/auth/revoke", json={"refresh_token": "garbage"})
    assert r.status_code == 204


def test_revoked_token_cannot_refresh(client: TestClient):
    client.post("/auth/register", json={"username": "lain", "password": "wired1234"})
    login = client.post("/auth/token", json={"username": "lain", "password": "wired1234"})
    refresh_token = login.json()["refresh_token"]

    client.post("/auth/revoke", json={"refresh_token": refresh_token})
    r = client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# Health check (smoke test for app startup)
# ---------------------------------------------------------------------------

def test_health(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
