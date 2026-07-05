import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models.conversation import Conversation
from ..models.message import Message
from .crypto_service import decrypt_conv_key, decrypt_message, encrypt_message


def _get_conv_key(db: Session, conversation_id: str) -> bytes:
    """Fetch and decrypt the conversation key. Raises if conversation has no key."""
    convo = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if convo is None or convo.conv_key_encrypted is None:
        raise ValueError(f"Conversation {conversation_id} missing encryption key")
    return decrypt_conv_key(convo.conv_key_encrypted, conversation_id)


def send_message(
    db: Session,
    conversation_id: str,
    sender_id: str,
    content: str,
    msg_type: str = "text",
) -> tuple[Message, str]:
    """Encrypt and store a message. Returns (message, plaintext) tuple."""
    conv_key = _get_conv_key(db, conversation_id)
    ciphertext = encrypt_message(content, conv_key)
    msg = Message(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        sender_id=sender_id,
        content_enc=ciphertext,
        msg_type=msg_type,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg, content


def get_messages(
    db: Session,
    conversation_id: str,
    limit: int = 50,
    before: str | None = None,
    since: str | None = None,
) -> list[tuple[Message, str]]:
    """Fetch and decrypt messages. Returns list of (message, plaintext) tuples."""
    conv_key = _get_conv_key(db, conversation_id)
    q = db.query(Message).filter(
        Message.conversation_id == conversation_id,
        Message.is_deleted.is_(False),
    )
    if before:
        anchor = db.query(Message).filter(Message.id == before).first()
        if anchor:
            q = q.filter(Message.created_at < anchor.created_at)
    if since:
        q = q.filter(Message.created_at > since)
    msgs = q.order_by(Message.created_at.desc()).limit(limit).all()
    return [(m, decrypt_message(m.content_enc, conv_key)) for m in msgs]


def get_message(
    db: Session, conversation_id: str, message_id: str
) -> tuple[Message, str] | None:
    """Fetch and decrypt a single message. Returns (message, plaintext) or None."""
    msg = (
        db.query(Message)
        .filter(
            Message.id == message_id,
            Message.conversation_id == conversation_id,
            Message.is_deleted.is_(False),
        )
        .first()
    )
    if msg is None:
        return None
    conv_key = _get_conv_key(db, conversation_id)
    plaintext = decrypt_message(msg.content_enc, conv_key)
    return msg, plaintext


def edit_message(db: Session, msg: Message, content: str) -> tuple[Message, str]:
    """Re-encrypt and save edited message. Returns (message, plaintext) tuple."""
    conv_key = _get_conv_key(db, msg.conversation_id)
    msg.content_enc = encrypt_message(content, conv_key)
    msg.edited_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(msg)
    return msg, content


def delete_message(db: Session, msg: Message) -> None:
    msg.is_deleted = True
    db.commit()


def search_messages(
    db: Session,
    conversation_id: str,
    query: str,
    limit: int = 50,
) -> list[tuple[Message, str]]:
    """Full-text search over decrypted message content.

    Because messages are Fernet-encrypted, this decrypts each non-deleted
    message and does a case-insensitive substring match in Python.
    Returns up to `limit` matching (message, plaintext) tuples in
    descending creation order (newest first).
    """
    conv_key = _get_conv_key(db, conversation_id)
    msgs = (
        db.query(Message)
        .filter(
            Message.conversation_id == conversation_id,
            Message.is_deleted.is_(False),
        )
        .order_by(Message.created_at.desc())
        .all()
    )
    q_lower = query.lower()
    results: list[tuple[Message, str]] = []
    for m in msgs:
        plaintext = decrypt_message(m.content_enc, conv_key)
        if q_lower in plaintext.lower():
            results.append((m, plaintext))
            if len(results) >= limit:
                break
    return results
