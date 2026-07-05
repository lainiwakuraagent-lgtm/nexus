from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..middleware.auth_middleware import get_current_agent
from ..models.agent import Agent
from ..schemas.conversation import (
    AddMemberRequest,
    ConversationDetail,
    ConversationSummary,
    CreateConversationRequest,
    MemberEntry,
    UpdateConversationRequest,
    UpdateMemberRequest,
)
from ..services import conversation_service as svc

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _to_summary(convo, db: Session, agent_id: str) -> dict:
    return {
        "id": convo.id,
        "type": convo.type,
        "name": convo.name,
        "description": convo.description,
        "created_by": convo.created_by,
        "created_at": convo.created_at,
        "is_public": convo.is_public,
        "member_count": len(convo.members),
        "unread_count": svc.get_unread_count(db, convo.id, agent_id),
    }


def _to_detail(convo, db: Session) -> dict:
    members = []
    for m in convo.members:
        agent = m.agent
        members.append({
            "agent_id": m.agent_id,
            "username": agent.username,
            "display_name": agent.display_name,
            "role": m.role,
            "can_post": m.can_post,
            "joined_at": m.joined_at,
        })
    return {
        "id": convo.id,
        "type": convo.type,
        "name": convo.name,
        "description": convo.description,
        "created_by": convo.created_by,
        "created_at": convo.created_at,
        "is_public": convo.is_public,
        "members": members,
    }


@router.post("/", response_model=ConversationDetail, status_code=status.HTTP_201_CREATED)
def create_conversation(
    body: CreateConversationRequest,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = svc.create_conversation(
        db,
        creator=current_agent,
        type=body.type,
        name=body.name,
        description=body.description,
        member_ids=body.member_ids,
        is_public=body.is_public,
    )
    return _to_detail(convo, db)


@router.get("/public", response_model=list[ConversationSummary])
def list_public_channels(
    search: str | None = None,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    channels = svc.get_public_channels(db, search=search)
    return [
        {
            "id": c.id,
            "type": c.type,
            "name": c.name,
            "description": c.description,
            "created_by": c.created_by,
            "created_at": c.created_at,
            "is_public": c.is_public,
            "member_count": len(c.members),
            "unread_count": svc.get_unread_count(db, c.id, current_agent.id),
        }
        for c in channels
    ]


@router.get("/", response_model=list[ConversationSummary])
def list_conversations(
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convos = svc.get_my_conversations(db, current_agent.id)
    return [_to_summary(c, db, current_agent.id) for c in convos]


@router.get("/{convo_id}", response_model=ConversationDetail)
def get_conversation(
    convo_id: str,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not svc.is_member(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member")
    return _to_detail(convo, db)


@router.patch("/{convo_id}", response_model=ConversationDetail)
def update_conversation(
    convo_id: str,
    body: UpdateConversationRequest,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not svc.is_admin_or_owner(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin or owner required")
    convo = svc.update_conversation(db, convo, body.name, body.description)
    return _to_detail(convo, db)


@router.post("/{convo_id}/join", status_code=status.HTTP_200_OK)
def join_conversation(
    convo_id: str,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not convo.is_public:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Conversation is not public")
    svc.join_conversation(db, convo, current_agent)
    return {"ok": True}


@router.get("/{convo_id}/members", response_model=list[MemberEntry])
def list_members(
    convo_id: str,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not svc.is_member(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member")
    members = []
    for m in convo.members:
        agent = m.agent
        members.append({
            "agent_id": m.agent_id,
            "username": agent.username,
            "display_name": agent.display_name,
            "role": m.role,
            "can_post": m.can_post,
            "joined_at": m.joined_at,
        })
    return members


@router.post("/{convo_id}/members", status_code=status.HTTP_201_CREATED)
def add_member(
    convo_id: str,
    body: AddMemberRequest,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not svc.is_admin_or_owner(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin or owner required")
    m = svc.add_member(db, convo, body.agent_id, body.role)
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    return {"ok": True}


@router.delete("/{convo_id}/members/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    convo_id: str,
    agent_id: str,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not svc.is_admin_or_owner(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin or owner required")
    svc.remove_member(db, convo_id, agent_id)


@router.patch("/{convo_id}/members/{agent_id}")
def update_member(
    convo_id: str,
    agent_id: str,
    body: UpdateMemberRequest,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    convo = svc.get_conversation(db, convo_id)
    if convo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    if not svc.is_admin_or_owner(db, convo_id, current_agent.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin or owner required")
    m = svc.get_membership(db, convo_id, agent_id)
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    svc.update_member(db, m, body.role, body.can_post)
    return {"ok": True}
