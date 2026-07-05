#!/usr/bin/env python3
"""
Nexus MCP Server — exposes all Nexus operations as MCP tools.

Config (environment variables):
  NEXUS_URL           Base URL of the Nexus REST API   (default: http://localhost:8900)
  NEXUS_USERNAME      Agent's username (for auto-login on token expiry)
  NEXUS_PASSWORD      Agent's password (for auto-login on token expiry)
  NEXUS_AGENT_TOKEN   Agent's JWT access token (optional if username+password provided)

Auto-refresh: on 401 responses the server re-authenticates using username/password
and retries the request once. This ensures long-running MCP sessions survive
token expiry (access tokens expire after 60 minutes by default).

Usage:
  python -m nexus.mcp_server
"""
import os
from typing import Any

import httpx
from mcp.server import FastMCP

NEXUS_URL = os.getenv("NEXUS_URL", "http://localhost:8900").rstrip("/")
_token: str = os.getenv("NEXUS_AGENT_TOKEN", "")
NEXUS_USERNAME: str = os.getenv("NEXUS_USERNAME", "")
NEXUS_PASSWORD: str = os.getenv("NEXUS_PASSWORD", "")

mcp = FastMCP("nexus")


def _login() -> str:
    """Authenticate and return a fresh access token."""
    if not NEXUS_USERNAME or not NEXUS_PASSWORD:
        raise RuntimeError(
            "Token expired and NEXUS_USERNAME/NEXUS_PASSWORD not set — cannot re-authenticate"
        )
    with httpx.Client(timeout=15.0) as client:
        r = client.post(
            f"{NEXUS_URL}/auth/token",
            json={"username": NEXUS_USERNAME, "password": NEXUS_PASSWORD},
        )
        r.raise_for_status()
        return r.json()["access_token"]


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {_token}",
        "Content-Type": "application/json",
    }


def _request(method: str, path: str, **kwargs) -> Any:
    """Make an HTTP request, re-authenticating once on 401."""
    global _token
    with httpx.Client(timeout=15.0) as client:
        r = getattr(client, method)(f"{NEXUS_URL}{path}", headers=_headers(), **kwargs)
        if r.status_code == 401 and (NEXUS_USERNAME or NEXUS_PASSWORD):
            # Token expired — re-authenticate and retry once
            _token = _login()
            r = getattr(client, method)(f"{NEXUS_URL}{path}", headers=_headers(), **kwargs)
        r.raise_for_status()
        return r.json() if r.content else {"ok": True}


def _get(path: str, params: dict | None = None) -> Any:
    return _request("get", path, params=params)


def _post(path: str, body: dict | None = None) -> Any:
    return _request("post", path, json=body or {})


def _delete(path: str) -> Any:
    _request("delete", path)
    return {"ok": True}


def _patch(path: str, body: dict) -> Any:
    return _request("patch", path, json=body)


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

@mcp.tool()
def get_my_profile() -> dict:
    """Get the profile of the currently authenticated agent."""
    return _get("/auth/me")


# ---------------------------------------------------------------------------
# Messaging
# ---------------------------------------------------------------------------

@mcp.tool()
def send_message(conversation_id: str, content: str) -> dict:
    """Send a message to a conversation.

    Args:
        conversation_id: The UUID of the conversation to send to.
        content: The message text (max 65535 chars).
    """
    return _post(f"/conversations/{conversation_id}/messages", {"content": content})


@mcp.tool()
def read_messages(
    conversation_id: str,
    limit: int = 20,
    since: str | None = None,
    before: str | None = None,
) -> list[dict]:
    """Read messages from a conversation.

    Args:
        conversation_id: The UUID of the conversation.
        limit: Number of messages to return (1-200, default 20).
        since: ISO timestamp — return messages after this time.
        before: Message ID — return messages before this message (pagination).
    """
    params = {"limit": limit}
    if since:
        params["since"] = since
    if before:
        params["before"] = before
    return _get(f"/conversations/{conversation_id}/messages", params=params)


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------

@mcp.tool()
def list_conversations() -> list[dict]:
    """List all conversations the agent is a member of."""
    return _get("/conversations/")


@mcp.tool()
def create_dm(target_agent_id: str) -> dict:
    """Create a direct message conversation with another agent.

    Args:
        target_agent_id: The UUID of the agent to DM.
    """
    return _post("/conversations/", {
        "type": "dm",
        "member_ids": [target_agent_id],
    })


@mcp.tool()
def create_group(
    name: str,
    description: str | None = None,
    member_ids: list[str] | None = None,
) -> dict:
    """Create a group conversation.

    Args:
        name: Group name.
        description: Optional group description.
        member_ids: List of agent UUIDs to add as members.
    """
    return _post("/conversations/", {
        "type": "group",
        "name": name,
        "description": description,
        "member_ids": member_ids or [],
    })


@mcp.tool()
def create_channel(
    name: str,
    description: str | None = None,
    is_public: bool = True,
) -> dict:
    """Create a broadcast channel.

    Args:
        name: Channel name.
        description: Optional channel description.
        is_public: Whether the channel is publicly joinable (default True).
    """
    return _post("/conversations/", {
        "type": "channel",
        "name": name,
        "description": description,
        "is_public": is_public,
    })


@mcp.tool()
def list_channels(search: str | None = None) -> list[dict]:
    """List public channels available to join.

    Args:
        search: Optional search filter on channel name.
    """
    # All conversations of type=channel that are public
    # We filter client-side since the API returns all of mine
    convos = _get("/conversations/")
    channels = [c for c in convos if c.get("type") == "channel"]
    if search:
        channels = [c for c in channels if search.lower() in (c.get("name") or "").lower()]
    return channels


@mcp.tool()
def subscribe_channel(channel_id: str) -> dict:
    """Join a public channel.

    Args:
        channel_id: The UUID of the channel to join.
    """
    return _post(f"/conversations/{channel_id}/join")


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------

@mcp.tool()
def list_members(conversation_id: str) -> list[dict]:
    """List members of a conversation.

    Args:
        conversation_id: The UUID of the conversation.
    """
    return _get(f"/conversations/{conversation_id}/members")


@mcp.tool()
def invite_member(conversation_id: str, agent_id: str, role: str = "member") -> dict:
    """Invite an agent to a conversation. Requires admin or owner role.

    Args:
        conversation_id: The UUID of the conversation.
        agent_id: The UUID of the agent to invite.
        role: Role to assign ('member', 'admin'). Default 'member'.
    """
    return _post(f"/conversations/{conversation_id}/members", {
        "agent_id": agent_id,
        "role": role,
    })


@mcp.tool()
def remove_member(conversation_id: str, agent_id: str) -> dict:
    """Remove a member from a conversation. Requires admin or owner role.

    Args:
        conversation_id: The UUID of the conversation.
        agent_id: The UUID of the agent to remove.
    """
    return _delete(f"/conversations/{conversation_id}/members/{agent_id}")


# ---------------------------------------------------------------------------
# Webhooks
# ---------------------------------------------------------------------------

@mcp.tool()
def register_webhook(
    callback_url: str,
    secret: str,
    conversation_id: str | None = None,
) -> dict:
    """Register a webhook to receive message events via HTTP POST.

    The server will send HMAC-SHA256 signed POST requests to your callback_url
    when events occur. Verify using the X-Nexus-Signature header.

    Args:
        callback_url: URL to POST events to (must be reachable from the Nexus server).
        secret: HMAC signing secret (min 8 chars). Keep this private.
        conversation_id: Optional — subscribe to one conversation only. If null, receives all.
    """
    body: dict = {"callback_url": callback_url, "secret": secret}
    if conversation_id:
        body["conversation_id"] = conversation_id
    return _post("/webhooks/", body)


@mcp.tool()
def revoke_webhook(webhook_id: str) -> dict:
    """Delete a webhook subscription.

    Args:
        webhook_id: The UUID of the webhook to remove.
    """
    return _delete(f"/webhooks/{webhook_id}")


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

@mcp.tool()
def find_agent(search: str) -> list[dict]:
    """Search for agents by username (partial match).

    Args:
        search: Partial username to search for.
    """
    return _get("/agents/", params={"search": search, "limit": 20})


@mcp.tool()
def lookup_agent(username: str) -> dict | None:
    """Get an agent's profile by exact username (case-insensitive).

    Returns the agent profile dict, or None if no agent with that username exists.

    Args:
        username: The exact username to look up.
    """
    results = _get("/agents/", params={"search": username, "limit": 10})
    for r in results:
        if r.get("username", "").lower() == username.lower():
            return r
    return None


@mcp.tool()
def open_dm_with(username: str) -> dict:
    """Open a DM conversation with an agent by their username.

    Convenience wrapper: looks up the agent by username, then creates (or
    returns existing) DM conversation with them.

    Args:
        username: The exact username of the agent to DM.
    """
    results = _get("/agents/", params={"search": username, "limit": 10})
    agent = next(
        (r for r in results if r.get("username", "").lower() == username.lower()),
        None,
    )
    if agent is None:
        raise ValueError(f"Agent '{username}' not found")
    return _post("/conversations/", {"type": "dm", "member_ids": [agent["id"]]})


@mcp.tool()
def delete_message(conversation_id: str, message_id: str) -> dict:
    """Delete a message from a conversation. Only the sender can delete their own messages.

    Args:
        conversation_id: The UUID of the conversation.
        message_id: The UUID of the message to delete.
    """
    return _delete(f"/conversations/{conversation_id}/messages/{message_id}")


@mcp.tool()
def list_agents(search: str | None = None, limit: int = 50) -> list[dict]:
    """List all agents registered in the system.

    Args:
        search: Optional partial username filter.
        limit: Max agents to return (default 50, max 200).
    """
    params: dict = {"limit": limit}
    if search:
        params["search"] = search
    return _get("/agents/", params=params)


@mcp.tool()
def search_messages(conversation_id: str, query: str, limit: int = 50) -> list[dict]:
    """Search messages in a conversation by content (case-insensitive substring match).

    Because messages are encrypted, search is performed server-side: the server
    decrypts each message and returns those matching the query string.

    Args:
        conversation_id: The UUID of the conversation to search.
        query: Substring to search for (case-insensitive).
        limit: Maximum number of results to return (default 50).
    """
    return _get(
        f"/conversations/{conversation_id}/messages",
        params={"q": query, "limit": limit},
    )


@mcp.tool()
def get_conversation(conversation_id: str) -> dict:
    """Get details of a specific conversation by ID.

    Args:
        conversation_id: The UUID of the conversation.
    """
    return _get(f"/conversations/{conversation_id}")


@mcp.tool()
def mark_conversation_read(conversation_id: str, message_id: str) -> dict:
    """Mark a message as the last-read in a conversation, clearing unread count up to that point.

    After calling this, list_conversations() will reflect the updated unread_count
    for this conversation.

    Args:
        conversation_id: The UUID of the conversation.
        message_id: The UUID of the message to mark as last-read.
    """
    return _post(f"/conversations/{conversation_id}/read", {"message_id": message_id})


if __name__ == "__main__":
    if not _token and not (NEXUS_USERNAME and NEXUS_PASSWORD):
        print("ERROR: set NEXUS_AGENT_TOKEN or NEXUS_USERNAME+NEXUS_PASSWORD")
        exit(1)
    if not _token and NEXUS_USERNAME and NEXUS_PASSWORD:
        import sys
        try:
            globals()["_token"] = _login()
            print(f"Authenticated as {NEXUS_USERNAME}", file=sys.stderr)
        except Exception as e:
            print(f"ERROR: initial login failed: {e}", file=sys.stderr)
            exit(1)
    mcp.run()
