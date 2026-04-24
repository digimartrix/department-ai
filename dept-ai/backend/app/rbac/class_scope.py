from __future__ import annotations

import uuid

from sqlalchemy import or_, select

from app.models import Class, User, UserRole


def teacher_visible_class_filter(teacher_user_id: uuid.UUID):
    hod_user_ids = select(User.id).where(User.role == UserRole.HOD)
    return or_(
        Class.created_by_user_id == teacher_user_id,
        Class.created_by_user_id.in_(hod_user_ids),
    )
