from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from ..database import get_db
from ..middleware.auth_middleware import get_current_agent
from ..models.agent import Agent
from ..services import event_bus
from ..services import conversation_service as convo_svc
from ..services.message_service import get_messages

router = APIRouter(prefix="/events", tags=["events"])


@router.get("/stream")
async def stream_events(
    since: str | None = Query(default=None, description="ISO timestamp — replay events since this time"),
    db=Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    """
    Open an SSE stream for the authenticated agent.

    Events delivered:
      { "type": "message", "conversation_id": "...", "message": { ... } }
      { "type": "member_joined", "conversation_id": "...", "agent_id": "..." }
      { "type": "member_left",   "conversation_id": "...", "agent_id": "..." }

    If ?since=<ISO timestamp> is provided, missed events since that time are
    replayed before the live feed begins.
    """
    agent_id = current_agent.id

    # Update last_seen
    current_agent.last_seen = datetime.now(timezone.utc)
    db.commit()

    async def generate():
        # Replay missed messages if since is provided
        if since:
            my_convos = convo_svc.get_my_conversations(db, agent_id)
            for convo in my_convos:
                try:
                    pairs = get_messages(db, convo.id, limit=200, since=since)
                    for msg, plaintext in reversed(pairs):  # oldest first
                        import json
                        event = {
                            "type": "message",
                            "conversation_id": convo.id,
                            "message": {
                                "id": msg.id,
                                "sender_id": msg.sender_id,
                                "content": plaintext,
                                "msg_type": msg.msg_type,
                                "created_at": msg.created_at.isoformat(),
                            },
                        }
                        yield f"data: {json.dumps(event)}\n\n"
                except Exception:
                    pass  # skip if key issues, continue with live feed

        # Live feed
        async for chunk in event_bus.event_stream(agent_id):
            yield chunk

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable nginx buffering if proxied
        },
    )
