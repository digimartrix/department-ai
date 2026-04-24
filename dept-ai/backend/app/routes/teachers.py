from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import invalidate_user_cache
from app.auth.security import get_password_hash
from app.config import get_settings
from app.db import get_db
from app.models import Class, Enrollment, Teacher, User, UserRole
from app.rbac.permissions import require_roles
from app.schemas import (
    ActionResult,
    TeacherAccessUpdate,
    TeacherCreate,
    TeacherImportResult,
    TeacherOut,
    TeacherPasswordReset,
    TeacherUpdate,
)
from app.services.import_service import import_teachers
from app.services.query_cache import (
    get_cached_developer_teachers,
    get_cached_teachers,
    invalidate_admin_stats_cache,
    invalidate_classes_cache,
    invalidate_teachers_cache,
    set_cached_developer_teachers,
    set_cached_teachers,
)
from app.utils.audit import log_action

router = APIRouter(prefix="/teachers", tags=["teachers"])
settings = get_settings()


def _is_protected_developer_account(user: User) -> bool:
    return user.username.strip().lower() in settings.developer_usernames_set


def _non_developer_teacher_stmt():
    stmt = select(Teacher).join(User, Teacher.user_id == User.id)
    if settings.developer_usernames_set:
        stmt = stmt.where(func.lower(User.username).notin_(settings.developer_usernames_set))
    return stmt


def _developer_teacher_stmt():
    stmt = select(Teacher).join(User, Teacher.user_id == User.id)
    if settings.developer_usernames_set:
        stmt = stmt.where(func.lower(User.username).in_(settings.developer_usernames_set))
    else:
        stmt = stmt.where(False)  # no configured developers
    return stmt


@router.get("", response_model=list[TeacherOut])
def list_teachers(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD)),
) -> list[TeacherOut]:
    cached = get_cached_teachers()
    if cached is not None:
        return cached

    teachers = (
        db.execute(_non_developer_teacher_stmt().options(joinedload(Teacher.user)).order_by(Teacher.name.asc()))
        .scalars()
        .all()
    )
    result = [TeacherOut.model_validate(teacher) for teacher in teachers]
    set_cached_teachers(result)
    return result


@router.get("/developers", response_model=list[TeacherOut])
def list_developer_accounts(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD)),
) -> list[TeacherOut]:
    cached = get_cached_developer_teachers()
    if cached is not None:
        return cached

    developers = (
        db.execute(_developer_teacher_stmt().options(joinedload(Teacher.user)).order_by(Teacher.name.asc()))
        .scalars()
        .all()
    )
    result = [TeacherOut.model_validate(teacher) for teacher in developers]
    set_cached_developer_teachers(result)
    return result


@router.post("", response_model=TeacherOut)
def create_teacher(
    payload: TeacherCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD)),
) -> TeacherOut:
    normalized_username = payload.username.strip()
    if len(normalized_username) < 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username must be at least 3 characters")

    if db.scalar(select(User).where(User.username == normalized_username)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    if db.scalar(select(Teacher).where(Teacher.emp_id == payload.emp_id)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Employee ID already exists")

    user = User(
        username=normalized_username,
        role=UserRole.TEACHER,
        password_hash=get_password_hash(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()

    teacher = Teacher(
        user_id=user.id,
        emp_id=payload.emp_id,
        name=payload.name,
        designation=payload.designation,
        phone=payload.phone,
        email=payload.email,
        department=payload.department,
    )
    db.add(teacher)
    db.flush()

    log_action(
        db,
        action="teachers.create",
        entity_type="teacher",
        entity_id=str(teacher.id),
        actor_user_id=str(current_user.id),
        details={"username": normalized_username, "emp_id": payload.emp_id},
    )

    db.commit()
    invalidate_user_cache(user.id)
    invalidate_teachers_cache()
    invalidate_admin_stats_cache()
    db.refresh(teacher)
    db.refresh(teacher, attribute_names=["user"])
    return TeacherOut.model_validate(teacher)


@router.patch("/{teacher_id}", response_model=TeacherOut)
def update_teacher(
    teacher_id: uuid.UUID,
    payload: TeacherUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD)),
) -> TeacherOut:
    teacher = db.scalar(select(Teacher).where(Teacher.id == teacher_id))
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found")

    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(teacher, key, value)

    log_action(
        db,
        action="teachers.update",
        entity_type="teacher",
        entity_id=str(teacher.id),
        actor_user_id=str(current_user.id),
        details=updates,
    )

    db.commit()
    invalidate_teachers_cache()
    db.refresh(teacher)
    db.refresh(teacher, attribute_names=["user"])
    return TeacherOut.model_validate(teacher)


@router.post("/{teacher_id}/reset-password", response_model=ActionResult)
def reset_teacher_password(
    teacher_id: uuid.UUID,
    payload: TeacherPasswordReset,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD)),
) -> ActionResult:
    teacher = db.scalar(select(Teacher).where(Teacher.id == teacher_id))
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found")

    user = db.scalar(select(User).where(User.id == teacher.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher user missing")

    user.password_hash = get_password_hash(payload.new_password)

    log_action(
        db,
        action="teachers.reset_password",
        entity_type="teacher",
        entity_id=str(teacher.id),
        actor_user_id=str(current_user.id),
    )

    db.commit()
    invalidate_user_cache(user.id)
    invalidate_teachers_cache()
    return ActionResult(message="Teacher password reset")


@router.post("/{teacher_id}/access", response_model=ActionResult)
def update_teacher_access(
    teacher_id: uuid.UUID,
    payload: TeacherAccessUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD)),
) -> ActionResult:
    teacher = db.scalar(select(Teacher).where(Teacher.id == teacher_id))
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found")

    user = db.scalar(select(User).where(User.id == teacher.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher user missing")

    if _is_protected_developer_account(user) and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Developer account cannot be disabled",
        )

    user.is_active = payload.is_active

    log_action(
        db,
        action="teachers.manage_access",
        entity_type="teacher",
        entity_id=str(teacher.id),
        actor_user_id=str(current_user.id),
        details={"is_active": payload.is_active},
    )

    db.commit()
    invalidate_user_cache(user.id)
    invalidate_teachers_cache()
    return ActionResult(message="Teacher access updated")


@router.post("/import", response_model=TeacherImportResult)
async def import_teacher_sheet(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD)),
) -> TeacherImportResult:
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing file name")

    content = await file.read()
    result = import_teachers(db=db, filename=file.filename, file_bytes=content)

    log_action(
        db,
        action="teachers.import",
        entity_type="teacher",
        entity_id="bulk",
        actor_user_id=str(current_user.id),
        details={
            "filename": file.filename,
            "processed_rows": result.processed_rows,
            "created_teachers": result.created_teachers,
            "updated_teachers": result.updated_teachers,
            "errors": len(result.errors),
        },
    )
    db.commit()
    invalidate_user_cache()
    invalidate_teachers_cache()
    invalidate_admin_stats_cache()
    return result


@router.delete("/{teacher_id}", response_model=ActionResult)
def delete_teacher(
    teacher_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD)),
) -> ActionResult:
    teacher = db.scalar(select(Teacher).where(Teacher.id == teacher_id))
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found")

    user = db.scalar(select(User).where(User.id == teacher.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher user missing")

    if _is_protected_developer_account(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Developer account cannot be deleted",
        )

    class_ids = db.execute(select(Class.id).where(Class.created_by_user_id == user.id)).scalars().all()

    enrollments_deleted = 0
    classes_deleted = 0
    if class_ids:
        enrollments_deleted = int(
            db.execute(delete(Enrollment).where(Enrollment.class_id.in_(class_ids))).rowcount or 0
        )
        classes_deleted = int(db.execute(delete(Class).where(Class.id.in_(class_ids))).rowcount or 0)

    db.delete(teacher)
    db.flush()
    db.delete(user)

    log_action(
        db,
        action="teachers.delete",
        entity_type="teacher",
        entity_id=str(teacher_id),
        actor_user_id=str(current_user.id),
        details={
            "teacher_username": user.username,
            "deleted_classes": classes_deleted,
            "deleted_enrollments": enrollments_deleted,
        },
    )

    db.commit()
    invalidate_user_cache(user.id)
    invalidate_classes_cache()
    invalidate_teachers_cache()
    invalidate_admin_stats_cache()
    return ActionResult(
        message=(
            f"Teacher account deleted. Removed {classes_deleted} classes and {enrollments_deleted} enrollments tied to this teacher."
        )
    )
