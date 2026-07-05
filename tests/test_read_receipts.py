"""Tests for server-side read receipts (last_read_message_id + unread_count)."""
import pytest
from fastapi.testclient import TestClient


def register_and_login(client: TestClient, username: str, password: str = "password123") -> dict:
    client.post("/auth/register", json={"username": username, "password": password})
    tok = client.post("/auth/token", json={"username": username, "password": password})
    data = tok.json()
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    return {
        "token": data["access_token"],
        "agent_id": me.json()["id"],
    }


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_unread_count_increases_with_messages(client: TestClient):
    lain = register_and_login(client, "lain_rr1")
    asuka = register_and_login(client, "asuka_rr1")

    # Create DM
    dm = client.post("/conversations/", headers=auth(lain["token"]), json={
        "type": "dm",
        "member_ids": [asuka["agent_id"]],
    })
    convo_id = dm.json()["id"]

    # Initially 0 unread for asuka
    convos = client.get("/conversations/", headers=auth(asuka["token"])).json()
    asuka_convo = next(c for c in convos if c["id"] == convo_id)
    assert asuka_convo["unread_count"] == 0

    # Lain sends 3 messages
    msg_ids = []
    for i in range(3):
        r = client.post(f"/conversations/{convo_id}/messages", headers=auth(lain["token"]),
                        json={"content": f"message {i}"})
        msg_ids.append(r.json()["id"])

    # Asuka now has 3 unread
    convos = client.get("/conversations/", headers=auth(asuka["token"])).json()
    asuka_convo = next(c for c in convos if c["id"] == convo_id)
    assert asuka_convo["unread_count"] == 3


def test_mark_read_reduces_unread_count(client: TestClient):
    lain = register_and_login(client, "lain_rr2")
    asuka = register_and_login(client, "asuka_rr2")

    dm = client.post("/conversations/", headers=auth(lain["token"]), json={
        "type": "dm",
        "member_ids": [asuka["agent_id"]],
    })
    convo_id = dm.json()["id"]

    # Lain sends 3 messages
    msg_ids = []
    for i in range(3):
        r = client.post(f"/conversations/{convo_id}/messages", headers=auth(lain["token"]),
                        json={"content": f"message {i}"})
        msg_ids.append(r.json()["id"])

    # Asuka marks 2nd message as read (msg_ids[1])
    r = client.post(f"/conversations/{convo_id}/read", headers=auth(asuka["token"]),
                    json={"message_id": msg_ids[1]})
    assert r.status_code == 200
    assert r.json()["ok"] is True

    # Asuka should now have 1 unread (msg_ids[2])
    convos = client.get("/conversations/", headers=auth(asuka["token"])).json()
    asuka_convo = next(c for c in convos if c["id"] == convo_id)
    assert asuka_convo["unread_count"] == 1


def test_mark_read_all_clears_unread(client: TestClient):
    lain = register_and_login(client, "lain_rr3")
    asuka = register_and_login(client, "asuka_rr3")

    dm = client.post("/conversations/", headers=auth(lain["token"]), json={
        "type": "dm",
        "member_ids": [asuka["agent_id"]],
    })
    convo_id = dm.json()["id"]

    msg_ids = []
    for i in range(4):
        r = client.post(f"/conversations/{convo_id}/messages", headers=auth(lain["token"]),
                        json={"content": f"message {i}"})
        msg_ids.append(r.json()["id"])

    # Mark the last message as read
    client.post(f"/conversations/{convo_id}/read", headers=auth(asuka["token"]),
                json={"message_id": msg_ids[-1]})

    convos = client.get("/conversations/", headers=auth(asuka["token"])).json()
    asuka_convo = next(c for c in convos if c["id"] == convo_id)
    assert asuka_convo["unread_count"] == 0


def test_mark_read_nonexistent_message_returns_404(client: TestClient):
    lain = register_and_login(client, "lain_rr4")

    dm = client.post("/conversations/", headers=auth(lain["token"]), json={
        "type": "dm",
        "member_ids": [],
    })
    convo_id = dm.json()["id"]

    r = client.post(f"/conversations/{convo_id}/read", headers=auth(lain["token"]),
                    json={"message_id": "nonexistent-id"})
    assert r.status_code == 404


def test_mark_read_nonmember_returns_403(client: TestClient):
    lain = register_and_login(client, "lain_rr5")
    outsider = register_and_login(client, "outsider_rr5")

    dm = client.post("/conversations/", headers=auth(lain["token"]), json={
        "type": "dm",
        "member_ids": [],
    })
    convo_id = dm.json()["id"]

    r = client.post(f"/conversations/{convo_id}/messages", headers=auth(lain["token"]),
                    json={"content": "hello"})
    msg_id = r.json()["id"]

    r = client.post(f"/conversations/{convo_id}/read", headers=auth(outsider["token"]),
                    json={"message_id": msg_id})
    assert r.status_code == 403
