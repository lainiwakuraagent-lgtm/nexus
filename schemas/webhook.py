from datetime import datetime

from pydantic import BaseModel, Field


class CreateWebhookRequest(BaseModel):
    callback_url: str = Field(max_length=1024)
    secret: str = Field(min_length=8, max_length=128)
    conversation_id: str | None = None  # null = all conversations for this agent


class UpdateWebhookRequest(BaseModel):
    is_active: bool


class WebhookSummary(BaseModel):
    id: str
    agent_id: str
    conversation_id: str | None
    callback_url: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}
