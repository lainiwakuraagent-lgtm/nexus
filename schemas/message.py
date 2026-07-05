from datetime import datetime

from pydantic import BaseModel, Field


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=65535)


class EditMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=65535)


class MarkReadRequest(BaseModel):
    message_id: str


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    sender_id: str
    content: str  # plaintext in Phase 1-2; decrypted in Phase 3+
    msg_type: str
    created_at: datetime
    edited_at: datetime | None
    is_deleted: bool

    model_config = {"from_attributes": True}
