"""REST API endpoints for Genie AI chat sessions and multi-turn ordering."""

import asyncio
import json
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import bearer_scheme, get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.chat import ChatMessageRequest, ChatReplyResponse, ChatSessionDetail, ChatSessionSummary
from app.services.chat_service import (
    get_chat_session_detail,
    handle_chat_turn,
    list_chat_sessions,
)

router = APIRouter(prefix="/api/chat", tags=["Genie Chat"])
logger = logging.getLogger(__name__)


def _sse_frame(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _reply_chunks(reply: str, max_chars: int = 24) -> list[str]:
    """Split text into word-safe chunks for incremental display in the chat UI."""
    chunks: list[str] = []
    current = ""
    for word in re.findall(r"\S+\s*", reply):
        if current and len(current) + len(word) > max_chars:
            chunks.append(current)
            current = ""
        current += word
    if current:
        chunks.append(current)
    return chunks


@router.post("", response_model=ChatReplyResponse)
async def send_chat_message(
    payload: ChatMessageRequest,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer token.")

    # Derive local self-URL automatically if caller hits a hosted domain.
    base_url = str(request.base_url).rstrip("/")
    mcp_url = f"{base_url}/mcp"
    try:
        return await handle_chat_turn(
            db=db,
            user=current_user,
            bearer_token=credentials.credentials,
            message=payload.message,
            session_id=payload.session_id,
            mcp_url=mcp_url,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Genie workflow encountered an error: {type(exc).__name__}",
        ) from exc


@router.post("/stream")
async def stream_chat_message(
    payload: ChatMessageRequest,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer token.")

    base_url = str(request.base_url).rstrip("/")
    mcp_url = f"{base_url}/mcp"

    async def event_stream():
        queue: asyncio.Queue[dict] = asyncio.Queue()

        async def push_event(evt: dict) -> None:
            await queue.put(evt)

        async def run_turn() -> None:
            try:
                response = await handle_chat_turn(
                    db=db,
                    user=current_user,
                    bearer_token=credentials.credentials,
                    message=payload.message,
                    session_id=payload.session_id,
                    mcp_url=mcp_url,
                    event_sink=push_event,
                )
                await queue.put({"event": "__done__", "response": response})
            except Exception as exc:
                logger.exception("Genie streaming workflow failed")
                await queue.put(
                    {
                        "event": "__error__",
                        "message": f"Genie workflow encountered an error: {type(exc).__name__}",
                    }
                )

        task = asyncio.create_task(run_turn())
        try:
            yield _sse_frame("status", {"message": "Understanding your request..."})
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=12)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue

                evt_name = item.get("event")
                if evt_name == "__done__":
                    response = item["response"]
                    for chunk in _reply_chunks(response.reply):
                        yield _sse_frame("token", {"text": chunk})
                        await asyncio.sleep(0.015)
                    yield _sse_frame("complete", response.model_dump(mode="json"))
                    break
                if evt_name == "__error__":
                    yield _sse_frame("error", {"message": item["message"]})
                    break
                if evt_name in {"tool_start", "tool_result"}:
                    payload_data = {k: v for k, v in item.items() if k != "event"}
                    yield _sse_frame(evt_name, payload_data)
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sessions", response_model=list[ChatSessionSummary])
def get_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_chat_sessions(db, current_user)


@router.get("/sessions/{session_id}", response_model=ChatSessionDetail)
def get_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    detail = get_chat_session_detail(db, current_user, session_id)
    if not detail:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    return detail
