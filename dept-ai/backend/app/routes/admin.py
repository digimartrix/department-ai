from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import invalidate_user_cache
from app.auth.security import get_password_hash
from app.config import get_settings
from app.db import get_db
from app.models import AuditLog, ChatMemory, ChatMessage, ChatSession, Class, Enrollment, Student, Teacher, User, UserRole
from app.rbac.permissions import require_developer, require_roles
from app.schemas import (
    ActionResult,
    AdminPurgeRequest,
    AdminPurgeResult,
    DeveloperAuditEventOut,
    DeveloperInsightsOut,
    RuntimeRequestEventOut,
    SeedHODRequest,
)
from app.services.query_cache import (
    get_cached_admin_stats,
    invalidate_admin_stats_cache,
    invalidate_chat_sessions_cache,
    invalidate_classes_cache,
    invalidate_teachers_cache,
    set_cached_admin_stats,
)
from app.services.runtime_monitor import clear_runtime_events, get_runtime_snapshot
from app.utils.audit import log_action

router = APIRouter(prefix="/admin", tags=["admin"])
settings = get_settings()

DESTRUCTIVE_AUDIT_ACTIONS = {
    "admin.purge",
    "teachers.delete",
    "classes.delete",
    "classes.delete_all",
}


def _rowcount(value: int | None) -> int:
    return int(value or 0)


def _delete_students_data(db: Session) -> dict[str, int]:
    enrollments_deleted = _rowcount(db.execute(delete(Enrollment)).rowcount)
    students_deleted = _rowcount(db.execute(delete(Student)).rowcount)
    return {"enrollments": enrollments_deleted, "students": students_deleted}


def _delete_classes_data(db: Session) -> dict[str, int]:
    enrollments_deleted = _rowcount(db.execute(delete(Enrollment)).rowcount)
    classes_deleted = _rowcount(db.execute(delete(Class)).rowcount)
    return {"enrollments": enrollments_deleted, "classes": classes_deleted}


def _delete_teacher_data(db: Session) -> dict[str, int]:
    teacher_user_ids_subquery = select(User.id).where(User.role == UserRole.TEACHER)
    if settings.developer_usernames_set:
        teacher_user_ids_subquery = teacher_user_ids_subquery.where(
            func.lower(User.username).notin_(settings.developer_usernames_set)
        )
    teacher_class_ids_subquery = select(Class.id).where(Class.created_by_user_id.in_(teacher_user_ids_subquery))

    enrollments_deleted = _rowcount(
        db.execute(delete(Enrollment).where(Enrollment.class_id.in_(teacher_class_ids_subquery))).rowcount
    )
    classes_deleted = _rowcount(db.execute(delete(Class).where(Class.id.in_(teacher_class_ids_subquery))).rowcount)
    teachers_deleted = _rowcount(db.execute(delete(Teacher).where(Teacher.user_id.in_(teacher_user_ids_subquery))).rowcount)
    users_deleted = _rowcount(db.execute(delete(User).where(User.id.in_(teacher_user_ids_subquery))).rowcount)
    return {
        "enrollments": enrollments_deleted,
        "classes": classes_deleted,
        "teachers": teachers_deleted,
        "teacher_users": users_deleted,
    }


def _delete_chat_data(db: Session) -> dict[str, int]:
    messages_deleted = _rowcount(db.execute(delete(ChatMessage)).rowcount)
    memory_deleted = _rowcount(db.execute(delete(ChatMemory)).rowcount)
    sessions_deleted = _rowcount(db.execute(delete(ChatSession)).rowcount)
    return {"chat_messages": messages_deleted, "chat_memory": memory_deleted, "chat_sessions": sessions_deleted}


def _delete_audit_data(db: Session) -> dict[str, int]:
    audit_deleted = _rowcount(db.execute(delete(AuditLog)).rowcount)
    return {"audit_logs": audit_deleted}


@router.post("/seed-hod", response_model=ActionResult)
def seed_hod(payload: SeedHODRequest, db: Session = Depends(get_db)) -> ActionResult:
    normalized_username = payload.username.strip()
    if len(normalized_username) < 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username must be at least 3 characters")

    existing_hod = db.scalar(select(User).where(User.role == UserRole.HOD))
    if existing_hod is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="HOD already exists")

    username_exists = db.scalar(select(User).where(User.username == normalized_username))
    if username_exists is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")

    hod = User(
        username=normalized_username,
        role=UserRole.HOD,
        password_hash=get_password_hash(payload.password),
        is_active=True,
    )
    db.add(hod)
    db.flush()

    log_action(
        db,
        action="admin.seed_hod",
        entity_type="user",
        entity_id=str(hod.id),
        actor_user_id=str(hod.id),
        details={"username": hod.username},
    )
    db.commit()
    invalidate_user_cache(hod.id)
    invalidate_admin_stats_cache()

    return ActionResult(message="HOD account created")


@router.get("/stats")
def admin_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD)),
) -> dict[str, int]:
    cached = get_cached_admin_stats()
    if cached is not None:
        return cached

    teacher_count_stmt = select(func.count(Teacher.id)).select_from(Teacher).join(User, User.id == Teacher.user_id)
    if settings.developer_usernames_set:
        teacher_count_stmt = teacher_count_stmt.where(func.lower(User.username).notin_(settings.developer_usernames_set))

    counts = db.execute(
        select(
            teacher_count_stmt.scalar_subquery().label("teachers"),
            select(func.count(Student.id)).scalar_subquery().label("students"),
            select(func.count(Class.id)).scalar_subquery().label("classes"),
        )
    ).one()
    result = {
        "teachers": int(counts.teachers or 0),
        "students": int(counts.students or 0),
        "classes": int(counts.classes or 0),
    }
    set_cached_admin_stats(result)
    return result


@router.get("/developer-insights", response_model=DeveloperInsightsOut)
def developer_insights(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_developer()),
) -> DeveloperInsightsOut:
    runtime_window_hours = 24
    slow_count, error_count, slow_events, error_events = get_runtime_snapshot(hours=runtime_window_hours, limit=20)

    now = datetime.now(timezone.utc)
    since_24h = now - timedelta(hours=24)

    recent_audit_rows = (
        db.execute(
            select(AuditLog)
            .where(AuditLog.created_at >= since_24h)
            .order_by(AuditLog.created_at.desc())
            .limit(500)
        )
        .scalars()
        .all()
    )

    import_failures_24h = 0
    destructive_actions_24h = 0
    risky_events: list[DeveloperAuditEventOut] = []

    for row in recent_audit_rows:
        details = row.details if isinstance(row.details, dict) else {}
        errors_count = int(details.get("errors", 0) or 0)
        is_import_failure = row.action in {"students.import", "teachers.import"} and errors_count > 0
        is_destructive = row.action in DESTRUCTIVE_AUDIT_ACTIONS

        if is_import_failure:
            import_failures_24h += 1
        if is_destructive:
            destructive_actions_24h += 1

        if is_import_failure or is_destructive:
            risky_events.append(
                DeveloperAuditEventOut(
                    created_at=row.created_at,
                    action=row.action,
                    entity_type=row.entity_type,
                    entity_id=row.entity_id,
                    actor_user_id=row.actor_user_id,
                    details=details or None,
                )
            )

    return DeveloperInsightsOut(
        generated_at=now,
        runtime_window_hours=runtime_window_hours,
        slow_requests_window_count=slow_count,
        server_errors_window_count=error_count,
        audit_events_24h=len(recent_audit_rows),
        import_failures_24h=import_failures_24h,
        destructive_actions_24h=destructive_actions_24h,
        recent_slow_requests=[RuntimeRequestEventOut(**event) for event in slow_events],
        recent_server_errors=[RuntimeRequestEventOut(**event) for event in error_events],
        recent_risky_audit_events=risky_events[:20],
    )


@router.post("/developer-insights/clear", response_model=ActionResult)
def clear_developer_runtime_insights(current_user: User = Depends(require_developer())) -> ActionResult:
    clear_runtime_events()
    return ActionResult(message="Developer runtime insights cleared")


@router.post("/purge", response_model=AdminPurgeResult)
def admin_purge_data(
    payload: AdminPurgeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD)),
) -> AdminPurgeResult:
    if payload.confirm_text.strip().upper() != "DELETE":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="confirm_text must be DELETE")

    deleted: dict[str, int] = {}

    if payload.action == "students":
        deleted = _delete_students_data(db)
    elif payload.action == "classes":
        deleted = _delete_classes_data(db)
    elif payload.action == "teachers":
        deleted = _delete_teacher_data(db)
    elif payload.action == "chat":
        deleted = _delete_chat_data(db)
    elif payload.action == "audit":
        deleted = _delete_audit_data(db)
    elif payload.action == "all_non_hod":
        for block in (
            _delete_chat_data(db),
            _delete_students_data(db),
            _delete_classes_data(db),
            _delete_teacher_data(db),
            _delete_audit_data(db),
        ):
            for key, value in block.items():
                deleted[key] = deleted.get(key, 0) + value
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported purge action")

    log_action(
        db,
        action="admin.purge",
        entity_type="system",
        entity_id=payload.action,
        actor_user_id=str(current_user.id),
        details={"deleted": deleted},
    )
    db.commit()
    invalidate_user_cache()
    invalidate_classes_cache()
    invalidate_teachers_cache()
    invalidate_admin_stats_cache()
    if payload.action in {"chat", "all_non_hod"}:
        invalidate_chat_sessions_cache()

    return AdminPurgeResult(
        action=payload.action,
        deleted=deleted,
        message="Purge completed",
    )
