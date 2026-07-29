"""Tests for POST /agents/{username}/heartbeat and GET /agents/fleet."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient


def _register_and_login(client: TestClient, username: str, password: str = "testpass123") -> str:
    client.post("/auth/register", json={"username": username, "display_name": f"{username}-machine", "password": password})
    r = client.post("/auth/token", json={"username": username, "password": password})
    return r.json()["access_token"]


# ---------------------------------------------------------------------------
# Heartbeat
# ---------------------------------------------------------------------------

def test_heartbeat_updates_last_seen(client: TestClient, db):
    token = _register_and_login(client, "lain")
    r = client.post(
        "/agents/lain/heartbeat",
        json={"status": "session_start"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    assert "last_seen" in data


def test_heartbeat_empty_body(client: TestClient, db):
    token = _register_and_login(client, "asuka")
    r = client.post(
        "/agents/asuka/heartbeat",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200


def test_heartbeat_wrong_agent_rejected(client: TestClient, db):
    token_lain = _register_and_login(client, "lain")
    _register_and_login(client, "asuka")
    r = client.post(
        "/agents/asuka/heartbeat",
        json={"status": "session_start"},
        headers={"Authorization": f"Bearer {token_lain}"},
    )
    assert r.status_code == 403


def test_heartbeat_requires_auth(client: TestClient, db):
    _register_and_login(client, "lain")
    r = client.post("/agents/lain/heartbeat", json={"status": "session_start"})
    assert r.status_code in (401, 403)


# ---------------------------------------------------------------------------
# Fleet
# ---------------------------------------------------------------------------

def test_fleet_returns_all_active_agents(client: TestClient, db):
    token = _register_and_login(client, "lain")
    _register_and_login(client, "asuka")
    r = client.get("/agents/fleet", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    agents = r.json()
    usernames = {a["username"] for a in agents}
    assert "lain" in usernames
    assert "asuka" in usernames


def test_fleet_includes_staleness_status(client: TestClient, db):
    token = _register_and_login(client, "lain")
    r = client.get("/agents/fleet", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    for agent in r.json():
        assert agent["status"] in ("active", "stale", "dark")


def test_fleet_active_after_heartbeat(client: TestClient, db):
    token = _register_and_login(client, "lain")
    client.post(
        "/agents/lain/heartbeat",
        json={"status": "session_start"},
        headers={"Authorization": f"Bearer {token}"},
    )
    r = client.get("/agents/fleet", headers={"Authorization": f"Bearer {token}"})
    lain_entry = next(a for a in r.json() if a["username"] == "lain")
    assert lain_entry["status"] == "active"


def test_fleet_dark_when_never_seen(client: TestClient, db):
    # Register ghost via API (never does login → last_seen stays None)
    client.post("/auth/register", json={"username": "ghost", "display_name": "ghost-machine", "password": "ghostpass123"})

    token = _register_and_login(client, "lain")
    r = client.get("/agents/fleet", headers={"Authorization": f"Bearer {token}"})
    ghost_entry = next(a for a in r.json() if a["username"] == "ghost")
    assert ghost_entry["status"] == "dark"
    assert ghost_entry["last_seen"] is None


def test_fleet_machine_field_is_display_name(client: TestClient, db):
    token = _register_and_login(client, "lain")
    r = client.get("/agents/fleet", headers={"Authorization": f"Bearer {token}"})
    lain_entry = next(a for a in r.json() if a["username"] == "lain")
    assert lain_entry["machine"] == "lain-machine"


def test_fleet_requires_auth(client: TestClient, db):
    r = client.get("/agents/fleet")
    assert r.status_code in (401, 403)
