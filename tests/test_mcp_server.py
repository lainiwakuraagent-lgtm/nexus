"""
MCP server tests — verify each tool generates the correct REST API call.

Uses unittest.mock to intercept _request calls without needing a live server.
All module-level globals (_token, NEXUS_URL, etc.) are reset between tests.
"""
import pytest
from unittest.mock import patch, MagicMock

import nexus.mcp_server as ms


@pytest.fixture(autouse=True)
def reset_globals(monkeypatch):
    monkeypatch.setattr(ms, "_token", "test-token")
    monkeypatch.setattr(ms, "NEXUS_URL", "http://test.local")
    monkeypatch.setattr(ms, "NEXUS_USERNAME", "")
    monkeypatch.setattr(ms, "NEXUS_PASSWORD", "")


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

def test_get_my_profile():
    with patch.object(ms, "_get", return_value={"username": "lain"}) as mock:
        result = ms.get_my_profile()
    mock.assert_called_once_with("/auth/me")
    assert result["username"] == "lain"


# ---------------------------------------------------------------------------
# Messaging
# ---------------------------------------------------------------------------

def test_send_message():
    with patch.object(ms, "_post", return_value={"id": "msg-1", "content": "hello world"}) as mock:
        result = ms.send_message("conv-abc", "hello world")
    mock.assert_called_once_with("/conversations/conv-abc/messages", {"content": "hello world"})
    assert result["id"] == "msg-1"


def test_read_messages_defaults():
    with patch.object(ms, "_get", return_value=[]) as mock:
        ms.read_messages("conv-abc")
    mock.assert_called_once_with("/conversations/conv-abc/messages", params={"limit": 20})


def test_read_messages_with_limit():
    with patch.object(ms, "_get", return_value=[]) as mock:
        ms.read_messages("conv-abc", limit=5)
    mock.assert_called_once_with("/conversations/conv-abc/messages", params={"limit": 5})


def test_read_messages_with_since():
    with patch.object(ms, "_get", return_value=[]) as mock:
        ms.read_messages("conv-abc", since="2026-01-01T00:00:00")
    args = mock.call_args
    assert args[0][0] == "/conversations/conv-abc/messages"
    assert "since" in args[1]["params"]
    assert args[1]["params"]["since"] == "2026-01-01T00:00:00"


def test_read_messages_with_before():
    with patch.object(ms, "_get", return_value=[]) as mock:
        ms.read_messages("conv-abc", before="msg-10")
    args = mock.call_args
    assert "before" in args[1]["params"]
    assert args[1]["params"]["before"] == "msg-10"


def test_delete_message():
    with patch.object(ms, "_delete", return_value={"ok": True}) as mock:
        ms.delete_message("conv-abc", "msg-123")
    mock.assert_called_once_with("/conversations/conv-abc/messages/msg-123")


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------

def test_list_conversations():
    with patch.object(ms, "_get", return_value=[{"id": "c1"}]) as mock:
        result = ms.list_conversations()
    mock.assert_called_once_with("/conversations/")
    assert result[0]["id"] == "c1"


def test_create_dm():
    with patch.object(ms, "_post", return_value={"id": "conv-1", "type": "dm"}) as mock:
        result = ms.create_dm("agent-xyz")
    mock.assert_called_once_with("/conversations/", {"type": "dm", "member_ids": ["agent-xyz"]})
    assert result["type"] == "dm"


def test_create_group_with_members():
    with patch.object(ms, "_post", return_value={"id": "conv-2"}) as mock:
        ms.create_group("dev-team", description="dev chat", member_ids=["a1", "a2"])
    mock.assert_called_once_with("/conversations/", {
        "type": "group",
        "name": "dev-team",
        "description": "dev chat",
        "member_ids": ["a1", "a2"],
    })


def test_create_group_defaults():
    with patch.object(ms, "_post", return_value={"id": "conv-3"}) as mock:
        ms.create_group("my-group")
    mock.assert_called_once_with("/conversations/", {
        "type": "group",
        "name": "my-group",
        "description": None,
        "member_ids": [],
    })


def test_create_channel_public():
    with patch.object(ms, "_post", return_value={"id": "conv-4", "type": "channel"}) as mock:
        ms.create_channel("announcements", description="broadcast", is_public=True)
    mock.assert_called_once_with("/conversations/", {
        "type": "channel",
        "name": "announcements",
        "description": "broadcast",
        "is_public": True,
    })


def test_create_channel_private():
    with patch.object(ms, "_post", return_value={"id": "conv-5"}) as mock:
        ms.create_channel("private-ops", is_public=False)
    call_body = mock.call_args[0][1]
    assert call_body["is_public"] is False


def test_subscribe_channel():
    with patch.object(ms, "_post", return_value={"ok": True}) as mock:
        ms.subscribe_channel("chan-1")
    mock.assert_called_once_with("/conversations/chan-1/join")


def test_list_channels_returns_only_channels():
    convos = [
        {"id": "c1", "type": "channel", "name": "general"},
        {"id": "c2", "type": "group", "name": "dev"},
        {"id": "c3", "type": "channel", "name": "announcements"},
        {"id": "c4", "type": "dm", "name": None},
    ]
    with patch.object(ms, "_get", return_value=convos):
        result = ms.list_channels()
    assert len(result) == 2
    assert all(c["type"] == "channel" for c in result)


def test_list_channels_search_filter():
    convos = [
        {"id": "c1", "type": "channel", "name": "general"},
        {"id": "c2", "type": "channel", "name": "announcements"},
    ]
    with patch.object(ms, "_get", return_value=convos):
        result = ms.list_channels(search="ann")
    assert len(result) == 1
    assert result[0]["name"] == "announcements"


def test_list_channels_search_case_insensitive():
    convos = [{"id": "c1", "type": "channel", "name": "General"}]
    with patch.object(ms, "_get", return_value=convos):
        result = ms.list_channels(search="gen")
    assert len(result) == 1


def test_get_conversation():
    with patch.object(ms, "_get", return_value={"id": "conv-99", "type": "group"}) as mock:
        result = ms.get_conversation("conv-99")
    mock.assert_called_once_with("/conversations/conv-99")
    assert result["id"] == "conv-99"


def test_mark_conversation_read():
    with patch.object(ms, "_post", return_value={"ok": True}) as mock:
        result = ms.mark_conversation_read("conv-abc", "msg-xyz")
    mock.assert_called_once_with("/conversations/conv-abc/read", {"message_id": "msg-xyz"})
    assert result["ok"] is True


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------

def test_list_members():
    with patch.object(ms, "_get", return_value=[{"agent_id": "a1"}]) as mock:
        result = ms.list_members("conv-abc")
    mock.assert_called_once_with("/conversations/conv-abc/members")
    assert result[0]["agent_id"] == "a1"


def test_invite_member_default_role():
    with patch.object(ms, "_post", return_value={"ok": True}) as mock:
        ms.invite_member("conv-abc", "agent-xyz")
    mock.assert_called_once_with(
        "/conversations/conv-abc/members",
        {"agent_id": "agent-xyz", "role": "member"},
    )


def test_invite_member_admin_role():
    with patch.object(ms, "_post", return_value={"ok": True}) as mock:
        ms.invite_member("conv-abc", "agent-xyz", role="admin")
    call_body = mock.call_args[0][1]
    assert call_body["role"] == "admin"


def test_remove_member():
    with patch.object(ms, "_delete", return_value={"ok": True}) as mock:
        ms.remove_member("conv-abc", "agent-xyz")
    mock.assert_called_once_with("/conversations/conv-abc/members/agent-xyz")


# ---------------------------------------------------------------------------
# Webhooks
# ---------------------------------------------------------------------------

def test_register_webhook_no_conversation():
    with patch.object(ms, "_post", return_value={"id": "wh-1"}) as mock:
        result = ms.register_webhook("https://example.com/hook", "my-secret")
    mock.assert_called_once_with("/webhooks/", {
        "callback_url": "https://example.com/hook",
        "secret": "my-secret",
    })
    assert result["id"] == "wh-1"


def test_register_webhook_with_conversation():
    with patch.object(ms, "_post", return_value={"id": "wh-2"}) as mock:
        ms.register_webhook("https://example.com/hook", "my-secret", conversation_id="conv-abc")
    call_body = mock.call_args[0][1]
    assert call_body["conversation_id"] == "conv-abc"
    assert call_body["callback_url"] == "https://example.com/hook"


def test_revoke_webhook():
    with patch.object(ms, "_delete", return_value={"ok": True}) as mock:
        ms.revoke_webhook("wh-123")
    mock.assert_called_once_with("/webhooks/wh-123")


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

def test_find_agent():
    with patch.object(ms, "_get", return_value=[{"username": "lain"}]) as mock:
        result = ms.find_agent("lain")
    mock.assert_called_once_with("/agents/", params={"search": "lain", "limit": 20})
    assert result[0]["username"] == "lain"


def test_list_agents_defaults():
    with patch.object(ms, "_get", return_value=[]) as mock:
        ms.list_agents()
    mock.assert_called_once_with("/agents/", params={"limit": 50})


def test_list_agents_with_search():
    with patch.object(ms, "_get", return_value=[]) as mock:
        ms.list_agents(search="asu", limit=10)
    mock.assert_called_once_with("/agents/", params={"limit": 10, "search": "asu"})


def test_search_messages():
    with patch.object(ms, "_get", return_value=[{"id": "m1", "content": "hello wired"}]) as mock:
        result = ms.search_messages("conv-abc", "wired")
    mock.assert_called_once_with(
        "/conversations/conv-abc/messages",
        params={"q": "wired", "limit": 50},
    )
    assert result[0]["content"] == "hello wired"


def test_search_messages_custom_limit():
    with patch.object(ms, "_get", return_value=[]) as mock:
        ms.search_messages("conv-abc", "test", limit=10)
    call_params = mock.call_args[1]["params"]
    assert call_params["limit"] == 10
    assert call_params["q"] == "test"


def test_lookup_agent_found():
    agents = [{"id": "a1", "username": "lain"}, {"id": "a2", "username": "asuka"}]
    with patch.object(ms, "_get", return_value=agents):
        result = ms.lookup_agent("lain")
    assert result is not None
    assert result["username"] == "lain"


def test_lookup_agent_case_insensitive():
    agents = [{"id": "a1", "username": "Lain"}]
    with patch.object(ms, "_get", return_value=agents):
        result = ms.lookup_agent("lain")
    assert result is not None
    assert result["username"] == "Lain"


def test_lookup_agent_not_found():
    with patch.object(ms, "_get", return_value=[]):
        result = ms.lookup_agent("ghost")
    assert result is None


def test_open_dm_with_success():
    agents = [{"id": "a42", "username": "asuka"}]
    dm_result = {"id": "conv-dm-1", "type": "dm"}
    with patch.object(ms, "_get", return_value=agents), \
         patch.object(ms, "_post", return_value=dm_result) as mock_post:
        result = ms.open_dm_with("asuka")
    mock_post.assert_called_once_with("/conversations/", {"type": "dm", "member_ids": ["a42"]})
    assert result["type"] == "dm"


def test_open_dm_with_unknown_agent():
    with patch.object(ms, "_get", return_value=[]):
        with pytest.raises(ValueError, match="not found"):
            ms.open_dm_with("nobody")


# ---------------------------------------------------------------------------
# Auto-refresh on 401
# ---------------------------------------------------------------------------

def test_auto_refresh_on_401(monkeypatch):
    """On 401, _request should call _login() and retry the request once."""
    monkeypatch.setattr(ms, "NEXUS_USERNAME", "lain")
    monkeypatch.setattr(ms, "NEXUS_PASSWORD", "secret")
    monkeypatch.setattr(ms, "_token", "expired-token")

    expired_resp = MagicMock()
    expired_resp.status_code = 401
    expired_resp.content = b""

    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.content = b'{"username":"lain"}'
    ok_resp.json.return_value = {"username": "lain"}
    ok_resp.raise_for_status = MagicMock()

    mock_http_client = MagicMock()
    mock_http_client.get.side_effect = [expired_resp, ok_resp]

    with patch.object(ms, "_login", return_value="fresh-token") as mock_login, \
         patch("nexus.mcp_server.httpx.Client") as mock_cls:
        mock_cls.return_value.__enter__.return_value = mock_http_client
        mock_cls.return_value.__exit__.return_value = False

        result = ms._request("get", "/auth/me")

    mock_login.assert_called_once()
    assert ms._token == "fresh-token"
    assert mock_http_client.get.call_count == 2
    assert result == {"username": "lain"}


def test_no_retry_without_credentials(monkeypatch):
    """Without credentials, a 401 should raise immediately without retry."""
    monkeypatch.setattr(ms, "NEXUS_USERNAME", "")
    monkeypatch.setattr(ms, "NEXUS_PASSWORD", "")

    resp_401 = MagicMock()
    resp_401.status_code = 401
    resp_401.content = b""
    resp_401.raise_for_status.side_effect = Exception("401 Unauthorized")

    mock_http_client = MagicMock()
    mock_http_client.get.return_value = resp_401

    with patch("nexus.mcp_server.httpx.Client") as mock_cls:
        mock_cls.return_value.__enter__.return_value = mock_http_client
        mock_cls.return_value.__exit__.return_value = False

        with pytest.raises(Exception, match="401"):
            ms._request("get", "/auth/me")

    # Only one call — no retry without credentials
    assert mock_http_client.get.call_count == 1


def test_login_raises_without_credentials():
    """_login() should raise RuntimeError when no credentials are configured."""
    with patch.object(ms, "NEXUS_USERNAME", ""), \
         patch.object(ms, "NEXUS_PASSWORD", ""):
        with pytest.raises(RuntimeError, match="NEXUS_USERNAME"):
            ms._login()
