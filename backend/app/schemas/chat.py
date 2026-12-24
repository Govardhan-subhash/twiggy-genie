"""Pydantic schemas for Genie chat sessions, messages, and tool trace."""

from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class ToolTraceItem(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    summary: str
    status: str = "success"  # success | error | blocked


class ChatMessageRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=64)
    message: str = Field(..., min_length=1, max_length=2000)


class ChatMessageResponse(BaseModel):
    id: int
    role: str
    content: str
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    preview_data: dict[str, Any] | None = None
    created_at: datetime


class ChatSessionSummary(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ChatSessionDetail(BaseModel):
    id: str
    title: str
    workflow_state: dict[str, Any] = Field(default_factory=dict)
    messages: list[ChatMessageResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ChatReplyResponse(BaseModel):
    session_id: str
    reply: str
    tool_calls: list[ToolTraceItem] = Field(default_factory=list)
    cart: dict[str, Any] | None = None
    preview: dict[str, Any] | None = None
    pending_approval: bool = False
    high_value_approval_required: bool = False
    dietary_confirmation: dict[str, str] | None = None
    restaurants: list[dict[str, Any]] = Field(default_factory=list)
    order: dict[str, Any] | None = None
    awaiting_clarification: bool = False
    ai_provider: str = "gemini"
