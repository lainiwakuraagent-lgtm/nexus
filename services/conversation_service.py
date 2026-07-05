import uuid

from sqlalchemy.orm import Session

from ..models.agent import Agent
from ..models.conversation import Conversation, ConversationMember
from ..models.message import Message
from .crypto_service import encrypt_conv_key, generate_conv_key


def create_conversation(
    db: Session,
    creator: Agent,
    type: str,
    name: str | None,
    description: str | None,
    member_ids: list[str],
    is_public: bool = False,
) -> Conversation:
    convo_id = str(uuid.uuid4())
    conv_key = generate_conv_key()
    encrypted_key = encrypt_conv_key(conv_key, convo_id)

    convo = Conversation(
        id=convo_id,
        type=type,
        name=name,
        description=description,
        created_by=creator.id,
        is_public=is_public,
        conv_key_encrypted=encrypted_key,
    )
    db.add(convo)
    db.flush()  # get convo.id before adding members

    # Creator is always owner
    db.add(ConversationMember(
        conversation_id=convo.id,
        agent_id=creator.id,
        role="owner",
        can_post=True,
    ))

    # Add requested members (skip if already added as creator)
    for agent_id in member_ids:
        if agent_id == creator.id:
            continue
        member = db.query(Agent).filter(Agent.id == agent_id, Agent.is_active.is_(True)).first()
        if member is None:
            continue
        db.add(ConversationMember(
            conversation_id=convo.id,
            agent_id=agent_id,
            role="member",
            can_post=(type != "channel"),  # channel subscribers can't post by default
        ))

    db.commit()
    db.refresh(convo)
    return convo


def get_my_conversations(db: Session, agent_id: str) -> list[Conversation]:
    memberships = (
        db.query(ConversationMember)
        .filter(ConversationMember.agent_id == agent_id)
        .all()
    )
    convo_ids = [m.conversation_id for m in memberships]
    return db.query(Conversation).filter(Conversation.id.in_(convo_ids)).all()


def get_conversation(db: Session, convo_id: str) -> Conversation | None:
    return db.query(Conversation).filter(Conversation.id == convo_id).first()


def get_membership(db: Session, convo_id: str, agent_id: str) -> ConversationMember | None:
    return (
        db.query(ConversationMember)
        .filter(
            ConversationMember.conversation_id == convo_id,
            ConversationMember.agent_id == agent_id,
        )
        .first()
    )


def is_member(db: Session, convo_id: str, agent_id: str) -> bool:
    return get_membership(db, convo_id, agent_id) is not None


def is_admin_or_owner(db: Session, convo_id: str, agent_id: str) -> bool:
    m = get_membership(db, convo_id, agent_id)
    return m is not None and m.role in ("owner", "admin")


def update_conversation(
    db: Session,
    convo: Conversation,
    name: str | None,
    description: str | None,
) -> Conversation:
    if name is not None:
        convo.name = name
    if description is not None:
        convo.description = description
    db.commit()
    db.refresh(convo)
    return convo


def join_conversation(db: Session, convo: Conversation, agent: Agent) -> ConversationMember:
    m = get_membership(db, convo.id, agent.id)
    if m is not None:
        return m
    m = ConversationMember(
        conversation_id=convo.id,
        agent_id=agent.id,
        role="subscriber",
        can_post=False,
    )
    db.add(m)
    db.commit()
    return m


def add_member(
    db: Session,
    convo: Conversation,
    agent_id: str,
    role: str = "member",
) -> ConversationMember | None:
    agent = db.query(Agent).filter(Agent.id == agent_id, Agent.is_active.is_(True)).first()
    if agent is None:
        return None
    existing = get_membership(db, convo.id, agent_id)
    if existing is not None:
        return existing
    m = ConversationMember(
        conversation_id=convo.id,
        agent_id=agent_id,
        role=role,
        can_post=(role in ("owner", "admin", "member")),
    )
    db.add(m)
    db.commit()
    return m


def remove_member(db: Session, convo_id: str, agent_id: str) -> bool:
    m = get_membership(db, convo_id, agent_id)
    if m is None:
        return False
    db.delete(m)
    db.commit()
    return True


def update_member(
    db: Session,
    m: ConversationMember,
    role: str | None,
    can_post: bool | None,
) -> ConversationMember:
    if role is not None:
        m.role = role
    if can_post is not None:
        m.can_post = can_post
    db.commit()
    return m


def get_public_channels(db: Session, search: str | None = None) -> list[Conversation]:
    """Return all public channels (type='channel', is_public=True), regardless of membership."""
    q = db.query(Conversation).filter(
        Conversation.type == "channel",
        Conversation.is_public.is_(True),
    )
    if search:
        q = q.filter(Conversation.name.ilike(f"%{search}%"))
    return q.all()


def mark_read(db: Session, convo_id: str, agent_id: str, message_id: str) -> bool:
    """Mark a message as the last-read for this agent in a conversation.
    Returns False if the message doesn't exist in the conversation."""
    msg = db.query(Message).filter(
        Message.id == message_id,
        Message.conversation_id == convo_id,
    ).first()
    if msg is None:
        return False
    m = get_membership(db, convo_id, agent_id)
    if m is None:
        return False
    m.last_read_message_id = message_id
    db.commit()
    return True


def get_unread_count(db: Session, convo_id: str, agent_id: str) -> int:
    """Count messages in convo posted after the agent's last_read_message_id."""
    m = get_membership(db, convo_id, agent_id)
    if m is None:
        return 0
    q = db.query(Message).filter(
        Message.conversation_id == convo_id,
        Message.is_deleted.is_(False),
    )
    if m.last_read_message_id is not None:
        anchor = db.query(Message).filter(Message.id == m.last_read_message_id).first()
        if anchor is not None:
            q = q.filter(Message.created_at > anchor.created_at)
    return q.count()
