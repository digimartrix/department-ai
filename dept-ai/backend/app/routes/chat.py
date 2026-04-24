from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ChatMemory, ChatMessage, ChatRole, ChatSession, Class, User, UserRole
from app.rbac.class_scope import teacher_visible_class_filter
from app.rbac.permissions import require_roles
from app.schemas import ActionResult, ChatMessageCreate, ChatMessageOut, ChatResponse, ChatSessionCreate, ChatSessionOut
from app.services.chat_agent import ChatAgent
from app.services.llm.memory import (
    build_memory_summary,
    get_memory_summary,
    invalidate_memory_summary,
    save_memory_summary,
)
from app.services.query_cache import (
    get_cached_chat_sessions,
    invalidate_chat_sessions_cache,
    set_cached_chat_sessions,
)
from app.utils.audit import log_action

router = APIRouter(prefix="/chat", tags=["chat"])
agent = ChatAgent()


def _get_user_session(db: Session, session_id: uuid.UUID, user_id: uuid.UUID) -> ChatSession:
    session = db.scalar(select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id))
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found")
    return session


def _ensure_class_scope(db: Session, class_id: uuid.UUID, current_user: User) -> None:
    stmt = select(Class).where(Class.id == class_id)
    if current_user.role == UserRole.TEACHER:
        stmt = stmt.where(teacher_visible_class_filter(current_user.id))
    clazz = db.scalar(stmt)
    if clazz is None:
        if current_user.role == UserRole.TEACHER:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access to this class")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")


@router.get("/sessions", response_model=list[ChatSessionOut])
def list_sessions(
    limit: int = Query(default=80, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> list[ChatSessionOut]:
    cached = get_cached_chat_sessions(current_user.id, limit)
    if cached is not None:
        return cached

    sessions = (
        db.execute(
            select(ChatSession)
            .where(ChatSession.user_id == current_user.id)
            .order_by(ChatSession.updated_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    result = [ChatSessionOut.model_validate(session) for session in sessions]
    set_cached_chat_sessions(current_user.id, limit, result)
    return result


@router.post("/sessions", response_model=ChatSessionOut)
def create_session(
    payload: ChatSessionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ChatSessionOut:
    if payload.class_id is not None:
        _ensure_class_scope(db, payload.class_id, current_user)

    session = ChatSession(
        user_id=current_user.id,
        class_id=payload.class_id,
        title=payload.title or "New Chat",
    )
    db.add(session)
    db.flush()

    log_action(
        db,
        action="chat.session_create",
        entity_type="chat_session",
        entity_id=str(session.id),
        actor_user_id=str(current_user.id),
        details={"class_id": str(payload.class_id) if payload.class_id else None},
    )

    db.commit()
    db.refresh(session)
    invalidate_chat_sessions_cache(current_user.id)
    return ChatSessionOut.model_validate(session)


@router.delete("/sessions/{session_id}", response_model=ActionResult)
def delete_session(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ActionResult:
    session = _get_user_session(db, session_id, current_user.id)
    db.delete(session)

    log_action(
        db,
        action="chat.session_delete",
        entity_type="chat_session",
        entity_id=str(session_id),
        actor_user_id=str(current_user.id),
        details=None,
    )

    db.commit()
    invalidate_chat_sessions_cache(current_user.id)
    invalidate_memory_summary(session_id)
    return ActionResult(message="Chat session deleted")


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageOut])
def list_messages(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> list[ChatMessageOut]:
    _get_user_session(db, session_id, current_user.id)
    messages = (
        db.execute(select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at.asc()))
        .scalars()
        .all()
    )
    return [ChatMessageOut.model_validate(message) for message in messages]


@router.delete("/sessions/{session_id}/messages", response_model=ActionResult)
def clear_messages(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ActionResult:
    session = _get_user_session(db, session_id, current_user.id)

    deleted_count = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .delete(synchronize_session=False)
    )
    db.query(ChatMemory).filter(ChatMemory.session_id == session.id).delete(synchronize_session=False)
    session.updated_at = datetime.now(timezone.utc)

    log_action(
        db,
        action="chat.messages_clear",
        entity_type="chat_session",
        entity_id=str(session.id),
        actor_user_id=str(current_user.id),
        details={"deleted_messages": int(deleted_count)},
    )

    db.commit()
    invalidate_chat_sessions_cache(current_user.id)
    invalidate_memory_summary(session.id)
    return ActionResult(message=f"Cleared {deleted_count} messages")


@router.post("/sessions/{session_id}/messages", response_model=ChatResponse)
def send_message(
    session_id: uuid.UUID,
    payload: ChatMessageCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ChatResponse:
    touched = db.execute(
        update(ChatSession)
        .where(ChatSession.id == session_id, ChatSession.user_id == current_user.id)
        .values(updated_at=datetime.now(timezone.utc))
    )
    if touched.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found")

    user_message = ChatMessage(session_id=session_id, role=ChatRole.USER, content=payload.message)
    db.add(user_message)

    existing_memory = get_memory_summary(db, session_id)
    assistant_text, tool_output, _ = agent.handle_message(
        db,
        current_user,
        session_id,
        payload.message,
        existing_memory_summary=existing_memory,
        scope_year=payload.scope_year,
        scope_section=payload.scope_section,
        request_base_url=str(request.base_url),
    )

    assistant_message = ChatMessage(
        session_id=session_id,
        role=ChatRole.ASSISTANT,
        content=assistant_text,
        tool_output=tool_output,
    )
    db.add(assistant_message)

    summary = save_memory_summary(
        db,
        session_id=session_id,
        summary=build_memory_summary(existing_memory, payload.message, assistant_text),
    )

    log_action(
        db,
        action="chat.message",
        entity_type="chat_session",
        entity_id=str(session_id),
        actor_user_id=str(current_user.id),
        details={"intent": tool_output.get("intent")},
    )

    db.commit()
    invalidate_chat_sessions_cache(current_user.id)

    return ChatResponse(
        assistant_message=ChatMessageOut.model_validate(assistant_message),
        tool_output=tool_output,
        memory_summary=summary or existing_memory,
    )


@router.get("/sessions/{session_id}/memory")
def get_session_memory(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> dict[str, str]:
    _get_user_session(db, session_id, current_user.id)
    return {"summary": get_memory_summary(db, session_id)}
