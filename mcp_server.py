#!/usr/bin/env python3
"""
Nexus MCP Server — exposes all Nexus operations as MCP tools.

Config (environment variables or .env):
  NEXUS_URL          Base URL of the Nexus REST API   (default: http://localhost:8900)
  NEXUS_AGENT_TOKEN  Agent's JWT access token          (required)

The MCP server is a thin HTTP client wrapper. It does not connect to the Nexus
database directly — it goes through the REST API like any other agent client.

Usage:
  python -m nexus.mcp_server
  # or via Claude Desktop MCP config
"""
import os
from typing import Any

import httpx
from mcp.server import FastMCP

NEXUS_URL = os.getenv("NEXUS_URL", "http://localhost:8900").rstrip("/")
NEXUS_TOKEN = os.getenv("NEXUS_AGENT_TOKEN", "")

mcp = FastMCP("nexus")


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {NEXUS_TOKEN}",
        "Content-Type": "application/json",
    }


def _get(path: str, params: dict | None = None) -> Any:
    with httpx.Client(timeout=15.0) as client:
        r = client.get(f"{NEXUS_URL}{path}", headers=_headers(), params=params)
        r.raise_for_status()
        return r.json()


def _post(path: str, body: dict | None = None) -> Any:
    with httpx.Client(timeout=15.0) as client:
        r = client.post(f"{NEXUS_URL}{path}", headers=_headers(), json=body or {})
        r.raise_for_status()
        return r.json() if r.content else {"ok": True}


def _delete(path: str) -> Any:
    with httpx.Client(timeout=15.0) as client:
        r = client.delete(f"{NEXUS_URL}{path}", headers=_headers())
        r.raise_for_status()
        return {"ok": True}


def _patch(path: str, body: dict) -> Any:
    with httpx.Client(timeout=15.0) as client:
        r = client.patch(f"{NEXUS_URL}{path}", headers=_headers(), json=body)
        r.raise_for_status()
        return r.json()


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
    """Search for agents by username.

    Args:
        search: Partial username to search for.
    """
    return _get("/agents/", params={"search": search, "limit": 20})


if __name__ == "__main__":
    if not NEXUS_TOKEN:
        print("ERROR: NEXUS_AGENT_TOKEN environment variable is required.")
        print("Set it to a valid JWT access token from POST /auth/token")
        exit(1)
    mcp.run()
