"""
In-memory asyncio event bus for SSE delivery.

Design:
- Each agent that has an open SSE stream has an asyncio.Queue.
- When a message is published, it goes into the queues of all conversation members.
- When a stream disconnects, the queue is removed.
- Events since last_seen are replayed on reconnect (pulled from message history).

Events are JSON-serializable dicts with a 'type' field.
"""
import asyncio
from collections import defaultdict
from typing import AsyncIterator
import json


# agent_id -> list[asyncio.Queue]
# A single agent may open multiple SSE connections (multiple devices/sessions).
_queues: dict[str, list[asyncio.Queue]] = defaultdict(list)


def subscribe(agent_id: str) -> asyncio.Queue:
    """Register a new SSE listener queue for this agent. Call on stream open."""
    q: asyncio.Queue = asyncio.Queue(maxsize=100)
    _queues[agent_id].append(q)
    return q


def unsubscribe(agent_id: str, q: asyncio.Queue) -> None:
    """Remove a listener queue. Call on stream disconnect."""
    if agent_id in _queues:
        try:
            _queues[agent_id].remove(q)
        except ValueError:
            pass
        if not _queues[agent_id]:
            del _queues[agent_id]


def publish(agent_ids: list[str], event: dict) -> None:
    """Publish an event to all queues for the given agents. Non-blocking."""
    for agent_id in agent_ids:
        for q in _queues.get(agent_id, []):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass  # drop if queue is full; agent should reconnect


async def event_stream(agent_id: str) -> AsyncIterator[str]:
    """Async generator yielding SSE-formatted strings for this agent."""
    q = subscribe(agent_id)
    try:
        while True:
            try:
                event = await asyncio.wait_for(q.get(), timeout=30.0)
                data = json.dumps(event)
                yield f"data: {data}\n\n"
            except asyncio.TimeoutError:
                # Keepalive ping
                yield ": keepalive\n\n"
    finally:
        unsubscribe(agent_id, q)
