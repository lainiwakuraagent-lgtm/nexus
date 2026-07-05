from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class CreateConversationRequest(BaseModel):
    type: Literal["dm", "group", "channel"]
    name: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    member_ids: list[str] = Field(default_factory=list)
    is_public: bool = False


class UpdateConversationRequest(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=512)


class MemberEntry(BaseModel):
    agent_id: str
    username: str
    display_name: str | None
    role: str
    can_post: bool
    joined_at: datetime

    model_config = {"from_attributes": True}


class AddMemberRequest(BaseModel):
    agent_id: str
    role: str = "member"


class UpdateMemberRequest(BaseModel):
    role: str | None = None
    can_post: bool | None = None


class ConversationSummary(BaseModel):
    id: str
    type: str
    name: str | None
    description: str | None
    created_by: str | None
    created_at: datetime
    is_public: bool
    member_count: int
    unread_count: int = 0

    model_config = {"from_attributes": True}


class ConversationDetail(BaseModel):
    id: str
    type: str
    name: str | None
    description: str | None
    created_by: str | None
    created_at: datetime
    is_public: bool
    members: list[MemberEntry]

    model_config = {"from_attributes": True}
