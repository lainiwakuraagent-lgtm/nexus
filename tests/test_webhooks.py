"""
Webhook CRUD endpoint tests for Nexus — Phase 4.
"""
import pytest
from fastapi.testclient import TestClient


def register_and_login(client: TestClient, username: str, password: str = "password123") -> dict:
    client.post("/auth/register", json={"username": username, "password": password})
    r = client.post("/auth/token", json={"username": username, "password": password})
    token = r.json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    return {"token": token, "agent_id": me.json()["id"]}


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_create_webhook(client: TestClient):
    lain = register_and_login(client, "lain")
    r = client.post("/webhooks/", headers=auth_headers(lain["token"]), json={
        "callback_url": "http://localhost:9000/hook",
        "secret": "supersecret123",
    })
    assert r.status_code == 201
    data = r.json()
    assert data["callback_url"] == "http://localhost:9000/hook"
    assert data["is_active"] is True
    assert data["agent_id"] == lain["agent_id"]
    assert "id" in data


def test_create_webhook_for_specific_conversation(client: TestClient):
    lain = register_and_login(client, "lain")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "g1", "member_ids": [],
    })
    convo_id = cr.json()["id"]
    r = client.post("/webhooks/", headers=auth_headers(lain["token"]), json={
        "callback_url": "http://localhost:9001/hook",
        "secret": "secret12345",
        "conversation_id": convo_id,
    })
    assert r.status_code == 201
    assert r.json()["conversation_id"] == convo_id


def test_list_webhooks(client: TestClient):
    lain = register_and_login(client, "lain")
    client.post("/webhooks/", headers=auth_headers(lain["token"]), json={
        "callback_url": "http://localhost:9000/hook",
        "secret": "supersecret123",
    })
    r = client.get("/webhooks/", headers=auth_headers(lain["token"]))
    assert r.status_code == 200
    assert len(r.json()) == 1


def test_delete_webhook(client: TestClient):
    lain = register_and_login(client, "lain")
    wr = client.post("/webhooks/", headers=auth_headers(lain["token"]), json={
        "callback_url": "http://localhost:9000/hook",
        "secret": "supersecret123",
    })
    webhook_id = wr.json()["id"]
    r = client.delete(f"/webhooks/{webhook_id}", headers=auth_headers(lain["token"]))
    assert r.status_code == 204
    # Should no longer appear in list
    r2 = client.get("/webhooks/", headers=auth_headers(lain["token"]))
    assert len(r2.json()) == 0


def test_update_webhook_deactivate(client: TestClient):
    lain = register_and_login(client, "lain")
    wr = client.post("/webhooks/", headers=auth_headers(lain["token"]), json={
        "callback_url": "http://localhost:9000/hook",
        "secret": "supersecret123",
    })
    webhook_id = wr.json()["id"]
    r = client.patch(f"/webhooks/{webhook_id}", headers=auth_headers(lain["token"]), json={
        "is_active": False,
    })
    assert r.status_code == 200
    assert r.json()["is_active"] is False


def test_delete_other_agent_webhook_fails(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    wr = client.post("/webhooks/", headers=auth_headers(lain["token"]), json={
        "callback_url": "http://localhost:9000/hook",
        "secret": "supersecret123",
    })
    webhook_id = wr.json()["id"]
    r = client.delete(f"/webhooks/{webhook_id}", headers=auth_headers(asuka["token"]))
    assert r.status_code == 404  # asuka can't see lain's webhook
