from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..middleware.auth_middleware import get_current_agent
from ..middleware.rate_limit import limiter, _exempt
from ..models.agent import Agent
from ..models.message import Message
from ..schemas.message import EditMessageRequest, MarkReadRequest, MessageOut, SendMessageRequest
from ..services import conversation_service as convo_svc
from ..services import event_bus
from ..services import message_service as msg_svc
from ..services import webhook_service as webhook_svc

router = APIRouter(prefix="/conversations", tags=["messages"])


def _msg_to_out(msg: Message, plaintext: str) -> dict:
    return {
        "id": msg.id,
        "conversation_id": msg.conversation_id,
        "sender_id": msg.sender_id,
        "content": plaintext,
        "msg_type": msg.msg_type,
        "created_at": msg.created_at,
        "edited_at": msg.edited_at,
        "is_deleted": msg.is_deleted,
    }


@router.post("/{convo_id}/messages", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute", exempt_when=_exempt)
def send_message(
    request: Request,
    convo_id: str,
    body: SendMessageRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = convo_svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    membership = convo_svc.get_membership(db, convo_id, current_agent.id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member")
    if not membership.can_post:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Posting not allowed in this conversation")
    msg, plaintext = msg_svc.send_message(db, convo_id, current_agent.id, body.content)

    # Build event payload
    event = {
        "type": "message",
        "conversation_id": convo_id,
        "message": {
            "id": msg.id,
            "sender_id": msg.sender_id,
            "content": plaintext,
            "msg_type": msg.msg_type,
            "created_at": msg.created_at.isoformat(),
        },
    }

    # Publish to SSE bus for all members
    member_ids = [m.agent_id for m in convo.members]
    event_bus.publish(member_ids, event)

    # Fire webhooks in background (per member)
    for agent_id in member_ids:
        webhooks = webhook_svc.get_webhooks_for_conversation(db, agent_id, convo_id)
        for ws in webhooks:
            background_tasks.add_task(webhook_svc.deliver_event, ws, event)

    return _msg_to_out(msg, plaintext)


@router.get("/{convo_id}/messages", response_model=list[MessageOut])
def get_messages(
    convo_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    before: str | None = Query(default=None),
    since: datetime | None = Query(default=None),
    q: str | None = Query(default=None, description="Full-text search query (case-insensitive substring)"),
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = convo_svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not convo_svc.is_member(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member")
    if q:
        pairs = msg_svc.search_messages(db, convo_id, q, limit=limit)
    else:
        pairs = msg_svc.get_messages(db, convo_id, limit=limit, before=before, since=since)
    return [_msg_to_out(m, pt) for m, pt in pairs]


@router.get("/{convo_id}/messages/{msg_id}", response_model=MessageOut)
def get_message(
    convo_id: str,
    msg_id: str,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = convo_svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not convo_svc.is_member(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member")
    result = msg_svc.get_message(db, convo_id, msg_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    msg, plaintext = result
    return _msg_to_out(msg, plaintext)


@router.patch("/{convo_id}/messages/{msg_id}", response_model=MessageOut)
def edit_message(
    convo_id: str,
    msg_id: str,
    body: EditMessageRequest,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = convo_svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not convo_svc.is_member(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member")
    result = msg_svc.get_message(db, convo_id, msg_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    msg, _ = result
    if msg.sender_id != current_agent.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Can only edit your own messages")
    msg, plaintext = msg_svc.edit_message(db, msg, body.content)
    return _msg_to_out(msg, plaintext)


@router.post("/{convo_id}/read", status_code=status.HTTP_200_OK)
def mark_read(
    convo_id: str,
    body: MarkReadRequest,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = convo_svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not convo_svc.is_member(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member")
    ok = convo_svc.mark_read(db, convo_id, current_agent.id, body.message_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    return {"ok": True}


@router.delete("/{convo_id}/messages/{msg_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_message(
    convo_id: str,
    msg_id: str,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = convo_svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not convo_svc.is_member(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member")
    result = msg_svc.get_message(db, convo_id, msg_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    msg, _ = result
    if msg.sender_id != current_agent.id and not convo_svc.is_admin_or_owner(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete this message")
    msg_svc.delete_message(db, msg)
