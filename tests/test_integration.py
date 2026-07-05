"""
Integration test — full Nexus flow from registration to message delivery.

This test simulates the intended use pattern:
  1. Two agents register (lain + asuka)
  2. Lain creates a DM with asuka
  3. Lain sends a message
  4. Asuka reads it
  5. Asuka replies
  6. Lain reads the reply
  7. Lain edits their message; asuka sees the edit
  8. Asuka deletes their own message
  9. Create a public channel; asuka joins it; lain broadcasts
  10. Webhook: lain registers a webhook (delivery is best-effort, just verify registration)
"""
import pytest
from fastapi.testclient import TestClient


def register_and_login(client: TestClient, username: str, password: str = "password123") -> dict:
    reg = client.post("/auth/register", json={"username": username, "password": password})
    assert reg.status_code == 201
    tok = client.post("/auth/token", json={"username": username, "password": password})
    assert tok.status_code == 200
    data = tok.json()
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    return {
        "token": data["access_token"],
        "refresh_token": data["refresh_token"],
        "agent_id": me.json()["id"],
        "username": username,
    }


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_full_dm_flow(client: TestClient):
    # 1. Registration
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")

    # 2. Lain creates DM
    dm = client.post("/conversations/", headers=auth(lain["token"]), json={
        "type": "dm",
        "member_ids": [asuka["agent_id"]],
    })
    assert dm.status_code == 201
    convo_id = dm.json()["id"]

    # Asuka should see the DM
    asuka_convos = client.get("/conversations/", headers=auth(asuka["token"]))
    assert asuka_convos.status_code == 200
    my_convo_ids = [c["id"] for c in asuka_convos.json()]
    assert convo_id in my_convo_ids

    # 3. Lain sends a message
    send = client.post(f"/conversations/{convo_id}/messages", headers=auth(lain["token"]),
                       json={"content": "Asuka, are you there?"})
    assert send.status_code == 201
    msg1_id = send.json()["id"]
    assert send.json()["content"] == "Asuka, are you there?"

    # 4. Asuka reads it
    msgs = client.get(f"/conversations/{convo_id}/messages", headers=auth(asuka["token"]))
    assert msgs.status_code == 200
    contents = [m["content"] for m in msgs.json()]
    assert "Asuka, are you there?" in contents

    # 5. Asuka replies
    reply = client.post(f"/conversations/{convo_id}/messages", headers=auth(asuka["token"]),
                        json={"content": "Yes, I'm here."})
    assert reply.status_code == 201
    msg2_id = reply.json()["id"]

    # 6. Lain reads the reply
    msgs2 = client.get(f"/conversations/{convo_id}/messages", headers=auth(lain["token"]))
    contents2 = [m["content"] for m in msgs2.json()]
    assert "Yes, I'm here." in contents2
    assert "Asuka, are you there?" in contents2

    # 7. Lain edits their message
    edit = client.patch(f"/conversations/{convo_id}/messages/{msg1_id}",
                        headers=auth(lain["token"]),
                        json={"content": "Asuka, are you still there?"})
    assert edit.status_code == 200
    assert edit.json()["content"] == "Asuka, are you still there?"
    assert edit.json()["edited_at"] is not None

    # Asuka sees the edit
    single = client.get(f"/conversations/{convo_id}/messages/{msg1_id}",
                        headers=auth(asuka["token"]))
    assert single.status_code == 200
    assert single.json()["content"] == "Asuka, are you still there?"

    # 8. Asuka deletes her reply
    delete = client.delete(f"/conversations/{convo_id}/messages/{msg2_id}",
                           headers=auth(asuka["token"]))
    assert delete.status_code == 204

    # No longer visible
    msgs3 = client.get(f"/conversations/{convo_id}/messages", headers=auth(lain["token"]))
    ids = [m["id"] for m in msgs3.json()]
    assert msg2_id not in ids


def test_channel_flow(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")

    # Lain creates public channel
    ch = client.post("/conversations/", headers=auth(lain["token"]), json={
        "type": "channel",
        "name": "announcements",
        "is_public": True,
    })
    assert ch.status_code == 201
    ch_id = ch.json()["id"]

    # Asuka joins
    join = client.post(f"/conversations/{ch_id}/join", headers=auth(asuka["token"]))
    assert join.status_code == 200

    # Asuka is now a subscriber (can_post=False by default for channels)
    members = client.get(f"/conversations/{ch_id}/members", headers=auth(lain["token"]))
    asuka_member = next((m for m in members.json() if m["agent_id"] == asuka["agent_id"]), None)
    assert asuka_member is not None
    assert asuka_member["role"] == "subscriber"

    # Lain broadcasts
    bcast = client.post(f"/conversations/{ch_id}/messages", headers=auth(lain["token"]),
                        json={"content": "Broadcast to all agents."})
    assert bcast.status_code == 201

    # Asuka can read
    msgs = client.get(f"/conversations/{ch_id}/messages", headers=auth(asuka["token"]))
    assert msgs.status_code == 200
    assert any(m["content"] == "Broadcast to all agents." for m in msgs.json())

    # Asuka (subscriber, can_post=False) cannot post
    fail_send = client.post(f"/conversations/{ch_id}/messages", headers=auth(asuka["token"]),
                             json={"content": "Trying to post"})
    assert fail_send.status_code == 403


def test_webhook_registration_in_flow(client: TestClient):
    lain = register_and_login(client, "lain")

    # Register a webhook (delivery to a fake URL — just test registration)
    wh = client.post("/webhooks/", headers=auth(lain["token"]), json={
        "callback_url": "http://127.0.0.1:9999/hook",  # nothing listening, that's OK
        "secret": "my-webhook-secret",
    })
    assert wh.status_code == 201
    assert wh.json()["is_active"] is True

    # Token refresh works
    refresh = client.post("/auth/refresh", json={"refresh_token": lain["refresh_token"]})
    assert refresh.status_code == 200
    new_token = refresh.json()["access_token"]

    # New token is valid
    me = client.get("/auth/me", headers=auth(new_token))
    assert me.status_code == 200
    assert me.json()["username"] == "lain"


def test_message_search(client: TestClient):
    lain = register_and_login(client, "lain")
    asuka = register_and_login(client, "asuka")

    # Setup DM
    dm = client.post("/conversations/", headers=auth(lain["token"]), json={
        "type": "dm", "member_ids": [asuka["agent_id"]],
    })
    convo_id = dm.json()["id"]

    # Send a few messages
    client.post(f"/conversations/{convo_id}/messages", headers=auth(lain["token"]),
                json={"content": "Hello from the wired"})
    client.post(f"/conversations/{convo_id}/messages", headers=auth(asuka["token"]),
                json={"content": "I hear you, pilot"})
    client.post(f"/conversations/{convo_id}/messages", headers=auth(lain["token"]),
                json={"content": "Are you connected?"})

    # Search by keyword present in one message
    r = client.get(f"/conversations/{convo_id}/messages",
                   headers=auth(lain["token"]), params={"q": "wired"})
    assert r.status_code == 200
    results = r.json()
    assert len(results) == 1
    assert "wired" in results[0]["content"]

    # Case-insensitive search
    r2 = client.get(f"/conversations/{convo_id}/messages",
                    headers=auth(lain["token"]), params={"q": "PILOT"})
    assert r2.status_code == 200
    assert len(r2.json()) == 1
    assert "pilot" in r2.json()[0]["content"].lower()

    # Search with no matches returns empty list
    r3 = client.get(f"/conversations/{convo_id}/messages",
                    headers=auth(lain["token"]), params={"q": "zzznomatch"})
    assert r3.status_code == 200
    assert r3.json() == []

    # Without q= returns all messages normally
    r4 = client.get(f"/conversations/{convo_id}/messages", headers=auth(lain["token"]))
    assert r4.status_code == 200
    assert len(r4.json()) == 3


def test_health_check(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
