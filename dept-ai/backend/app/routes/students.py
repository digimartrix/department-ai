from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Class, Enrollment, Student, User, UserRole
from app.rbac.class_scope import teacher_visible_class_filter
from app.rbac.permissions import require_roles
from app.schemas import StudentCreate, StudentOut, StudentUpdate
from app.services.query_cache import invalidate_admin_stats_cache, invalidate_classes_cache
from app.utils.audit import log_action

router = APIRouter(prefix="/students", tags=["students"])


def _teacher_scoped_students(db: Session, teacher_id: uuid.UUID):
    return (
        select(Student)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .join(Class, Class.id == Enrollment.class_id)
        .where(teacher_visible_class_filter(teacher_id))
        .where(or_(Enrollment.end_date.is_(None), Enrollment.end_date >= date.today()))
        .distinct()
    )


def _can_teacher_access_student(db: Session, teacher_id: uuid.UUID, student_id: uuid.UUID) -> bool:
    stmt = (
        select(Student.id)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .join(Class, Class.id == Enrollment.class_id)
        .where(teacher_visible_class_filter(teacher_id))
        .where(Student.id == student_id)
        .where(or_(Enrollment.end_date.is_(None), Enrollment.end_date >= date.today()))
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none() is not None


def _ensure_class_access(db: Session, class_id: uuid.UUID, current_user: User) -> Class:
    stmt = select(Class).where(Class.id == class_id)
    if current_user.role == UserRole.TEACHER:
        stmt = stmt.where(teacher_visible_class_filter(current_user.id))
    clazz = db.scalar(stmt)
    if clazz is None:
        if current_user.role == UserRole.TEACHER:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access to class")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")
    return clazz


@router.get("", response_model=list[StudentOut])
def list_students(
    class_id: uuid.UUID | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> list[StudentOut]:
    if current_user.role == UserRole.HOD:
        stmt = select(Student)
        if class_id:
            stmt = (
                stmt.join(Enrollment, Enrollment.student_id == Student.id)
                .where(
                    and_(
                        Enrollment.class_id == class_id,
                        or_(Enrollment.end_date.is_(None), Enrollment.end_date >= date.today()),
                    )
                )
                .distinct()
            )
    else:
        stmt = _teacher_scoped_students(db, current_user.id)
        if class_id:
            stmt = stmt.where(Class.id == class_id)

    students = db.execute(stmt.order_by(Student.roll_no.asc()).limit(limit)).scalars().all()
    return [StudentOut.model_validate(student) for student in students]


@router.post("", response_model=StudentOut)
def create_student(
    payload: StudentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> StudentOut:
    existing = db.scalar(select(Student).where(Student.roll_no == payload.roll_no))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Student roll_no already exists")

    student = Student(
        roll_no=payload.roll_no,
        name=payload.name,
        year=payload.year,
        section=payload.section,
        email=payload.email,
        phone=payload.phone,
        cgpa=payload.cgpa,
        department=payload.department,
    )
    db.add(student)
    db.flush()

    if payload.class_id is not None:
        _ensure_class_access(db, payload.class_id, current_user)
        db.add(
            Enrollment(
                student_id=student.id,
                class_id=payload.class_id,
                start_date=student.created_at.date() if student.created_at else date.today(),
            )
        )

    log_action(
        db,
        action="students.create",
        entity_type="student",
        entity_id=str(student.id),
        actor_user_id=str(current_user.id),
        details=payload.model_dump(),
    )

    db.commit()
    invalidate_admin_stats_cache()
    if payload.class_id is not None:
        invalidate_classes_cache()
    db.refresh(student)
    return StudentOut.model_validate(student)


@router.patch("/{student_id}", response_model=StudentOut)
def update_student(
    student_id: uuid.UUID,
    payload: StudentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> StudentOut:
    student = db.scalar(select(Student).where(Student.id == student_id))
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    if current_user.role == UserRole.TEACHER and not _can_teacher_access_student(db, current_user.id, student_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access to student")

    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(student, key, value)

    log_action(
        db,
        action="students.update",
        entity_type="student",
        entity_id=str(student.id),
        actor_user_id=str(current_user.id),
        details=updates,
    )

    db.commit()
    db.refresh(student)
    return StudentOut.model_validate(student)
