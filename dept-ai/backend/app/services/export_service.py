from __future__ import annotations

import csv
import uuid
from datetime import date
from datetime import datetime, timezone
from io import StringIO
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth.security import create_signed_token, decode_token
from app.config import get_settings
from app.models import Class, Enrollment, Student, User, UserRole
from app.rbac.class_scope import teacher_visible_class_filter

EXPORT_PURPOSE = "class_csv_export"


def ensure_user_can_access_class(db: Session, user: User, class_id: uuid.UUID) -> Class:
    stmt = select(Class).where(Class.id == class_id)
    if user.role == UserRole.TEACHER:
        stmt = stmt.where(teacher_visible_class_filter(user.id))
    clazz = db.scalar(stmt)
    if clazz is None:
        if user.role == UserRole.TEACHER:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access to this class")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")

    return clazz


def _normalize_base_url(base_url: str | None, fallback: str) -> str:
    selected = (base_url or "").strip() or fallback
    return selected.rstrip("/")


def generate_export_link(
    user: User,
    class_id: uuid.UUID,
    request_base_url: str | None = None,
) -> tuple[str, datetime]:
    settings = get_settings()
    token, expires_at = create_signed_token(
        {
            "sub": str(user.id),
            "class_id": str(class_id),
            "purpose": EXPORT_PURPOSE,
        },
        expires_minutes=settings.export_token_ttl_minutes,
    )
    base_url = _normalize_base_url(request_base_url, settings.backend_base_url)
    url = f"{base_url}/import-export/download?token={token}"
    return url, expires_at


def decode_export_token(token: str) -> dict[str, Any]:
    try:
        payload = decode_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid export token") from exc
    if payload.get("purpose") != EXPORT_PURPOSE:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid export token")
    return payload


def create_class_export_csv(db: Session, class_id: uuid.UUID) -> str:
    rows = db.execute(
        select(Student)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .where(Enrollment.class_id == class_id)
        .where(or_(Enrollment.end_date.is_(None), Enrollment.end_date >= date.today()))
        .distinct()
        .order_by(Student.roll_no.asc())
    ).scalars().all()

    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["roll_no", "name", "year", "section", "email", "phone", "cgpa", "department"])

    for student in rows:
        writer.writerow(
            [
                student.roll_no,
                student.name,
                student.year,
                student.section,
                student.email or "",
                student.phone or "",
                student.cgpa if student.cgpa is not None else "",
                student.department,
            ]
        )

    return output.getvalue()
