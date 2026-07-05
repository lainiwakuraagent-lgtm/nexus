import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    type: Mapped[str] = mapped_column(String(16), nullable=False)  # 'dm' | 'group' | 'channel'
    name: Mapped[str | None] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("agents.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Server-encrypted conversation key. Encrypted with a key derived from (secret_key, convo.id).
    # Protects DB dumps; server can always decrypt (server-side encryption, not E2E).
    conv_key_encrypted: Mapped[str | None] = mapped_column(Text)

    members = relationship("ConversationMember", back_populates="conversation")
    messages = relationship("Message", back_populates="conversation")


class ConversationMember(Base):
    __tablename__ = "conversation_members"

    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id"), primary_key=True
    )
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agents.id"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="member")
    # 'owner' | 'admin' | 'member' | 'subscriber'
    can_post: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    # Encrypted conversation key — NULL until Phase 3 (encryption layer)
    conv_key_enc: Mapped[str | None] = mapped_column(Text)
    last_read_message_id: Mapped[str | None] = mapped_column(String(36), nullable=True, default=None)

    conversation = relationship("Conversation", back_populates="members")
    agent = relationship("Agent", back_populates="memberships")
