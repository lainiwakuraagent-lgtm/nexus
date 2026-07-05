"""
Conversation and messaging endpoint tests for Nexus — Phase 2.
"""
import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def register_and_login(client: TestClient, username: str, password: str = "password123") -> dict:
    client.post("/auth/register", json={"username": username, "password": password})
    r = client.post("/auth/token", json={"username": username, "password": password})
    data = r.json()
    agent_id_r = client.post("/auth/register", json={"username": username, "password": password})
    # agent_id from /auth/me
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    return {
        "token": data["access_token"],
        "agent_id": me.json()["id"],
        "username": username,
    }


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Agent listing
# ---------------------------------------------------------------------------

def test_list_agents(client: TestClient):
    lain = register_and_login(client, "lain")
    register_and_login(client, "asuka")
    r = client.get("/agents/", headers=auth_headers(lain["token"]))
    assert r.status_code == 200
    usernames = [a["username"] for a in r.json()]
    assert "lain" in usernames
    assert "asuka" in usernames


def test_get_agent_by_id(client: TestClient):
    lain = register_and_login(client, "lain")
    r = client.get(f"/agents/{lain['agent_id']}", headers=auth_headers(lain["token"]))
    assert r.status_code == 200
    assert r.json()["username"] == "lain"


def test_get_agent_not_found(client: TestClient):
    lain = register_and_login(client, "lain")
    r = client.get("/agents/does-not-exist", headers=auth_headers(lain["token"]))
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Conversation creation
# ---------------------------------------------------------------------------

def test_create_group_conversation(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    r = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group",
        "name": "test-group",
        "member_ids": [asuka["agent_id"]],
    })
    assert r.status_code == 201
    data = r.json()
    assert data["type"] == "group"
    assert data["name"] == "test-group"
    member_ids = [m["agent_id"] for m in data["members"]]
    assert lain["agent_id"] in member_ids
    assert asuka["agent_id"] in member_ids


def test_create_dm(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    r = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "dm",
        "member_ids": [asuka["agent_id"]],
    })
    assert r.status_code == 201
    assert r.json()["type"] == "dm"


def test_create_public_channel(client: TestClient):
    lain = register_and_login(client, "lain")
    r = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "channel",
        "name": "announcements",
        "is_public": True,
    })
    assert r.status_code == 201
    assert r.json()["is_public"] is True


# ---------------------------------------------------------------------------
# Conversation listing and access
# ---------------------------------------------------------------------------

def test_list_my_conversations(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "g1", "member_ids": [],
    })
    r = client.get("/conversations/", headers=auth_headers(lain["token"]))
    assert r.status_code == 200
    assert len(r.json()) >= 1


def test_get_conversation_as_member(client: TestClient):
    lain = register_and_login(client, "lain")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "g1", "member_ids": [],
    })
    convo_id = cr.json()["id"]
    r = client.get(f"/conversations/{convo_id}", headers=auth_headers(lain["token"]))
    assert r.status_code == 200
    assert r.json()["id"] == convo_id


def test_get_conversation_not_member(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "private", "member_ids": [],
    })
    convo_id = cr.json()["id"]
    r = client.get(f"/conversations/{convo_id}", headers=auth_headers(asuka["token"]))
    assert r.status_code == 403


# ---------------------------------------------------------------------------
# Public channel join
# ---------------------------------------------------------------------------

def test_join_public_channel(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "channel", "name": "pub", "is_public": True,
    })
    convo_id = cr.json()["id"]
    r = client.post(f"/conversations/{convo_id}/join", headers=auth_headers(asuka["token"]))
    assert r.status_code == 200
    # Asuka should now see the conversation
    r2 = client.get(f"/conversations/{convo_id}", headers=auth_headers(asuka["token"]))
    assert r2.status_code == 200


def test_join_private_conversation_fails(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "private", "is_public": False,
    })
    convo_id = cr.json()["id"]
    r = client.post(f"/conversations/{convo_id}/join", headers=auth_headers(asuka["token"]))
    assert r.status_code == 403


# ---------------------------------------------------------------------------
# Public channel discovery
# ---------------------------------------------------------------------------

def test_list_public_channels_visible_to_non_member(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    # Lain creates a public channel
    client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "channel", "name": "wired", "is_public": True,
    })
    # Asuka (not a member) should still see it
    r = client.get("/conversations/public", headers=auth_headers(asuka["token"]))
    assert r.status_code == 200
    names = [c["name"] for c in r.json()]
    assert "wired" in names


def test_list_public_channels_excludes_private(client: TestClient):
    lain = register_and_login(client, "lain")
    client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "channel", "name": "secret", "is_public": False,
    })
    r = client.get("/conversations/public", headers=auth_headers(lain["token"]))
    assert r.status_code == 200
    names = [c["name"] for c in r.json()]
    assert "secret" not in names


def test_list_public_channels_search_filter(client: TestClient):
    lain = register_and_login(client, "lain")
    client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "channel", "name": "alpha", "is_public": True,
    })
    client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "channel", "name": "beta", "is_public": True,
    })
    r = client.get("/conversations/public?search=alp", headers=auth_headers(lain["token"]))
    assert r.status_code == 200
    names = [c["name"] for c in r.json()]
    assert "alpha" in names
    assert "beta" not in names


# ---------------------------------------------------------------------------
# Member management
# ---------------------------------------------------------------------------

def test_add_and_remove_member(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "g1", "member_ids": [],
    })
    convo_id = cr.json()["id"]

    # Add asuka
    r = client.post(f"/conversations/{convo_id}/members",
                    headers=auth_headers(lain["token"]),
                    json={"agent_id": asuka["agent_id"]})
    assert r.status_code == 201

    # Check she's there
    members = client.get(f"/conversations/{convo_id}/members", headers=auth_headers(lain["token"]))
    member_ids = [m["agent_id"] for m in members.json()]
    assert asuka["agent_id"] in member_ids

    # Remove her
    r2 = client.delete(f"/conversations/{convo_id}/members/{asuka['agent_id']}",
                       headers=auth_headers(lain["token"]))
    assert r2.status_code == 204


# ---------------------------------------------------------------------------
# Messaging
# ---------------------------------------------------------------------------

def test_send_and_read_message(client: TestClient):
    lain = register_and_login(client, "lain")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "chat", "member_ids": [],
    })
    convo_id = cr.json()["id"]

    r = client.post(f"/conversations/{convo_id}/messages",
                    headers=auth_headers(lain["token"]),
                    json={"content": "hello wired"})
    assert r.status_code == 201
    msg = r.json()
    assert msg["content"] == "hello wired"
    assert msg["sender_id"] == lain["agent_id"]

    # Read it back
    r2 = client.get(f"/conversations/{convo_id}/messages", headers=auth_headers(lain["token"]))
    assert r2.status_code == 200
    contents = [m["content"] for m in r2.json()]
    assert "hello wired" in contents


def test_send_message_not_member(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "private", "member_ids": [],
    })
    convo_id = cr.json()["id"]
    r = client.post(f"/conversations/{convo_id}/messages",
                    headers=auth_headers(asuka["token"]),
                    json={"content": "intruder"})
    assert r.status_code == 403


def test_edit_own_message(client: TestClient):
    lain = register_and_login(client, "lain")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "chat", "member_ids": [],
    })
    convo_id = cr.json()["id"]
    msg_r = client.post(f"/conversations/{convo_id}/messages",
                        headers=auth_headers(lain["token"]),
                        json={"content": "original"})
    msg_id = msg_r.json()["id"]

    r = client.patch(f"/conversations/{convo_id}/messages/{msg_id}",
                     headers=auth_headers(lain["token"]),
                     json={"content": "edited"})
    assert r.status_code == 200
    assert r.json()["content"] == "edited"
    assert r.json()["edited_at"] is not None


def test_edit_other_message_fails(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "chat", "member_ids": [asuka["agent_id"]],
    })
    convo_id = cr.json()["id"]
    msg_r = client.post(f"/conversations/{convo_id}/messages",
                        headers=auth_headers(lain["token"]),
                        json={"content": "lain's message"})
    msg_id = msg_r.json()["id"]

    r = client.patch(f"/conversations/{convo_id}/messages/{msg_id}",
                     headers=auth_headers(asuka["token"]),
                     json={"content": "hacked"})
    assert r.status_code == 403


def test_delete_own_message(client: TestClient):
    lain = register_and_login(client, "lain")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "chat", "member_ids": [],
    })
    convo_id = cr.json()["id"]
    msg_r = client.post(f"/conversations/{convo_id}/messages",
                        headers=auth_headers(lain["token"]),
                        json={"content": "delete me"})
    msg_id = msg_r.json()["id"]

    r = client.delete(f"/conversations/{convo_id}/messages/{msg_id}",
                      headers=auth_headers(lain["token"]))
    assert r.status_code == 204

    # Should not appear in listing
    r2 = client.get(f"/conversations/{convo_id}/messages", headers=auth_headers(lain["token"]))
    ids = [m["id"] for m in r2.json()]
    assert msg_id not in ids


def test_get_single_message(client: TestClient):
    lain = register_and_login(client, "lain")
    cr = client.post("/conversations/", headers=auth_headers(lain["token"]), json={
        "type": "group", "name": "chat", "member_ids": [],
    })
    convo_id = cr.json()["id"]
    msg_r = client.post(f"/conversations/{convo_id}/messages",
                        headers=auth_headers(lain["token"]),
                        json={"content": "specific"})
    msg_id = msg_r.json()["id"]

    r = client.get(f"/conversations/{convo_id}/messages/{msg_id}",
                   headers=auth_headers(lain["token"]))
    assert r.status_code == 200
    assert r.json()["content"] == "specific"
