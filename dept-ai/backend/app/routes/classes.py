from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Class, Enrollment, Student, User, UserRole
from app.rbac.class_scope import teacher_visible_class_filter
from app.rbac.permissions import require_roles
from app.schemas import (
    ActionResult,
    ClassBulkCreateRequest,
    ClassBulkCreateResult,
    ClassCreate,
    ClassDeleteAllResult,
    ClassOut,
    ClassStatsOut,
    ClassUpdate,
    StudentOut,
)
from app.services.query_cache import (
    get_cached_classes,
    invalidate_admin_stats_cache,
    invalidate_classes_cache,
    set_cached_classes,
)
from app.utils.audit import log_action

router = APIRouter(prefix="/classes", tags=["classes"])


def _get_class_for_view(db: Session, class_id: uuid.UUID, current_user: User) -> Class:
    stmt = select(Class).where(Class.id == class_id)
    if current_user.role == UserRole.TEACHER:
        stmt = stmt.where(teacher_visible_class_filter(current_user.id))
    clazz = db.scalar(stmt)
    if clazz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")
    return clazz


def _get_class_for_manage(db: Session, class_id: uuid.UUID, current_user: User) -> Class:
    stmt = select(Class).where(Class.id == class_id)
    if current_user.role == UserRole.TEACHER:
        stmt = stmt.where(Class.created_by_user_id == current_user.id)
    clazz = db.scalar(stmt)
    if clazz is None:
        if current_user.role == UserRole.TEACHER:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No permission to modify this class")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")
    return clazz


def _class_student_counts(db: Session, class_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not class_ids:
        return {}

    rows = db.execute(
        select(
            Enrollment.class_id,
            func.count(func.distinct(Enrollment.student_id)).label("student_count"),
        )
        .where(Enrollment.class_id.in_(class_ids))
        .where(or_(Enrollment.end_date.is_(None), Enrollment.end_date >= date.today()))
        .group_by(Enrollment.class_id)
    ).all()
    return {row.class_id: int(row.student_count or 0) for row in rows}


def _to_class_out(clazz: Class, student_count: int = 0) -> ClassOut:
    return ClassOut(
        id=clazz.id,
        academic_year=clazz.academic_year,
        year_of_study=clazz.year_of_study,
        section=clazz.section,
        label=clazz.label,
        created_by_user_id=clazz.created_by_user_id,
        created_at=clazz.created_at,
        student_count=student_count,
    )


@router.get("", response_model=list[ClassOut])
def list_classes(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> list[ClassOut]:
    cached = get_cached_classes(current_user.id, current_user.role)
    if cached is not None:
        return cached

    active_enrollment_join = and_(
        Enrollment.class_id == Class.id,
        or_(Enrollment.end_date.is_(None), Enrollment.end_date >= date.today()),
    )
    stmt = (
        select(
            Class,
            func.count(func.distinct(Enrollment.student_id)).label("student_count"),
        )
        .outerjoin(Enrollment, active_enrollment_join)
        .group_by(Class.id)
        .order_by(Class.created_at.desc())
    )
    if current_user.role == UserRole.TEACHER:
        stmt = stmt.where(teacher_visible_class_filter(current_user.id))

    rows = db.execute(stmt).all()
    result = [_to_class_out(row[0], int(row.student_count or 0)) for row in rows]
    set_cached_classes(current_user.id, current_user.role, result)
    return result


@router.get("/stats", response_model=ClassStatsOut)
def class_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ClassStatsOut:
    class_filter = []
    if current_user.role == UserRole.TEACHER:
        class_filter.append(teacher_visible_class_filter(current_user.id))

    scope_subquery = select(
        Class.id.label("class_id"),
        Class.year_of_study.label("year_of_study"),
        Class.section.label("section"),
        Class.academic_year.label("academic_year"),
    ).where(*class_filter).subquery()

    class_scope_stats = db.execute(
        select(
            func.count(scope_subquery.c.class_id).label("classes"),
            func.count(func.distinct(scope_subquery.c.year_of_study)).label("years"),
            func.count(func.distinct(scope_subquery.c.section)).label("sections"),
            func.count(func.distinct(scope_subquery.c.academic_year)).label("academic_years"),
        )
    ).one()

    student_count_stmt = (
        select(func.count(func.distinct(Enrollment.student_id)))
        .select_from(Enrollment)
        .join(scope_subquery, scope_subquery.c.class_id == Enrollment.class_id)
        .where(or_(Enrollment.end_date.is_(None), Enrollment.end_date >= date.today()))
    )
    students_count = int(db.scalar(student_count_stmt) or 0)

    return ClassStatsOut(
        classes=int(class_scope_stats.classes or 0),
        students=students_count,
        years=int(class_scope_stats.years or 0),
        sections=int(class_scope_stats.sections or 0),
        academic_years=int(class_scope_stats.academic_years or 0),
    )


@router.post("", response_model=ClassOut)
def create_class(
    payload: ClassCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ClassOut:
    academic_year = payload.academic_year.strip()
    section = payload.section.strip().upper()
    label = payload.label.strip() if payload.label else f"Y{payload.year_of_study}-{section}"

    if not academic_year:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="academic_year is required")
    if not section:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="section is required")
    if not label:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="label is required")

    existing_slot = db.scalar(
        select(Class).where(
            Class.created_by_user_id == current_user.id,
            Class.academic_year == academic_year,
            Class.year_of_study == payload.year_of_study,
            Class.section == section,
        )
    )
    if existing_slot is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Class already exists for academic year {academic_year}, "
                f"year {payload.year_of_study}, section {section}"
            ),
        )

    clazz = Class(
        academic_year=academic_year,
        year_of_study=payload.year_of_study,
        section=section,
        label=label,
        created_by_user_id=current_user.id,
    )
    db.add(clazz)
    db.flush()

    log_action(
        db,
        action="classes.create",
        entity_type="class",
        entity_id=str(clazz.id),
        actor_user_id=str(current_user.id),
        details=payload.model_dump(),
    )

    db.commit()
    db.refresh(clazz)
    invalidate_classes_cache()
    invalidate_admin_stats_cache()
    return _to_class_out(clazz, _class_student_counts(db, [clazz.id]).get(clazz.id, 0))


@router.patch("/{class_id}", response_model=ClassOut)
def update_class(
    class_id: uuid.UUID,
    payload: ClassUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ClassOut:
    clazz = _get_class_for_manage(db, class_id, current_user)

    next_academic_year = payload.academic_year.strip() if payload.academic_year is not None else clazz.academic_year
    next_year = payload.year_of_study if payload.year_of_study is not None else clazz.year_of_study
    next_section = payload.section.strip().upper() if payload.section is not None else clazz.section

    if not next_academic_year:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="academic_year is required")
    if not next_section:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="section is required")

    owner_user_id = clazz.created_by_user_id
    slot_conflict = db.scalar(
        select(Class).where(
            Class.id != clazz.id,
            Class.created_by_user_id == owner_user_id,
            Class.academic_year == next_academic_year,
            Class.year_of_study == next_year,
            Class.section == next_section,
        )
    )
    if slot_conflict is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Class already exists for academic year {next_academic_year}, "
                f"year {next_year}, section {next_section}"
            ),
        )

    clazz.academic_year = next_academic_year
    clazz.year_of_study = next_year
    clazz.section = next_section
    clazz.label = f"Y{next_year}-{next_section}"

    log_action(
        db,
        action="classes.update",
        entity_type="class",
        entity_id=str(clazz.id),
        actor_user_id=str(current_user.id),
        details={
            "academic_year": next_academic_year,
            "year_of_study": next_year,
            "section": next_section,
        },
    )

    db.commit()
    db.refresh(clazz)
    invalidate_classes_cache()
    return _to_class_out(clazz, _class_student_counts(db, [clazz.id]).get(clazz.id, 0))


@router.delete("/{class_id}", response_model=ActionResult)
def delete_class(
    class_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ActionResult:
    clazz = _get_class_for_manage(db, class_id, current_user)
    db.delete(clazz)

    log_action(
        db,
        action="classes.delete",
        entity_type="class",
        entity_id=str(class_id),
        actor_user_id=str(current_user.id),
    )
    db.commit()
    invalidate_classes_cache()
    invalidate_admin_stats_cache()
    return ActionResult(message="Class deleted")


@router.delete("", response_model=ClassDeleteAllResult)
def delete_all_classes(
    all_users: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ClassDeleteAllResult:
    if all_users and current_user.role != UserRole.HOD:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only HOD can delete all users' classes")

    if all_users:
        deleted_classes = int(db.execute(delete(Class)).rowcount or 0)
    else:
        deleted_classes = int(
            db.execute(delete(Class).where(Class.created_by_user_id == current_user.id)).rowcount or 0
        )

    log_action(
        db,
        action="classes.delete_all",
        entity_type="class",
        entity_id="all" if all_users else "mine",
        actor_user_id=str(current_user.id),
        details={"deleted_classes": deleted_classes},
    )
    db.commit()
    invalidate_classes_cache()
    invalidate_admin_stats_cache()
    return ClassDeleteAllResult(deleted_classes=deleted_classes, message="Classes deleted")


@router.post("/bulk-generate", response_model=ClassBulkCreateResult)
def bulk_generate_classes(
    payload: ClassBulkCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ClassBulkCreateResult:
    years = sorted(set(payload.years))
    if any(year < 1 or year > 4 for year in years):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Years must be between 1 and 4")

    academic_year = payload.academic_year.strip()
    if not academic_year:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="academic_year is required")

    sections: list[str] = []
    for raw_section in payload.sections:
        section = raw_section.strip().upper()
        if section and section not in sections:
            sections.append(section)
    if not sections:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one non-empty section is required")

    existing_rows = (
        db.execute(
            select(Class).where(
                Class.created_by_user_id == current_user.id,
                Class.academic_year == academic_year,
            )
        )
        .scalars()
        .all()
    )
    existing_by_slot = {(clazz.year_of_study, clazz.section): clazz for clazz in existing_rows}

    created_items: list[Class] = []
    existing_items: list[Class] = []
    label_prefix = payload.label_prefix.strip()

    for year in years:
        for section in sections:
            slot_key = (year, section)
            existing = existing_by_slot.get(slot_key)
            if existing is not None:
                existing_items.append(existing)
                continue

            label = f"{label_prefix}-Y{year}-{section}" if label_prefix else f"Y{year}-{section}"
            clazz = Class(
                academic_year=academic_year,
                year_of_study=year,
                section=section,
                label=label,
                created_by_user_id=current_user.id,
            )
            db.add(clazz)
            db.flush()
            created_items.append(clazz)
            existing_by_slot[slot_key] = clazz

    log_action(
        db,
        action="classes.bulk_generate",
        entity_type="class",
        entity_id="bulk",
        actor_user_id=str(current_user.id),
        details={
            "academic_year": academic_year,
            "years": years,
            "sections": sections,
            "created_count": len(created_items),
            "existing_count": len(existing_items),
        },
    )

    db.commit()
    invalidate_classes_cache()
    invalidate_admin_stats_cache()

    result_class_ids = [item.id for item in [*created_items, *existing_items]]
    counts = _class_student_counts(db, result_class_ids)
    return ClassBulkCreateResult(
        created_count=len(created_items),
        existing_count=len(existing_items),
        created_classes=[_to_class_out(item, counts.get(item.id, 0)) for item in created_items],
        existing_classes=[_to_class_out(item, counts.get(item.id, 0)) for item in existing_items],
    )


@router.get("/{class_id}/students", response_model=list[StudentOut])
def class_students(
    class_id: uuid.UUID,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> list[StudentOut]:
    _get_class_for_view(db, class_id, current_user)

    students = (
        db.execute(
            select(Student)
            .join(Enrollment, Enrollment.student_id == Student.id)
            .where(
                and_(
                    Enrollment.class_id == class_id,
                    or_(Enrollment.end_date.is_(None), Enrollment.end_date >= date.today()),
                )
            )
            .distinct()
            .order_by(Student.roll_no.asc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return [StudentOut.model_validate(student) for student in students]
