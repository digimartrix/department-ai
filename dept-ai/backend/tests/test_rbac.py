from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import UserRole
from tests.conftest import auth_header_for_user, create_user


def test_teacher_cannot_access_teacher_list(client, db_session: Session):
    teacher = create_user(db_session, "teacher1", UserRole.TEACHER)

    response = client.get("/teachers", headers=auth_header_for_user(teacher))

    assert response.status_code == 403


def test_hod_can_access_teacher_list(client, db_session: Session):
    hod = create_user(db_session, "hod1", UserRole.HOD)
    create_user(db_session, "teacher1", UserRole.TEACHER)

    response = client.get("/teachers", headers=auth_header_for_user(hod))

    assert response.status_code == 200


def test_login_works_with_trimmed_username(client, db_session: Session):
    create_user(db_session, "trimmed_user", UserRole.TEACHER)

    response = client.post("/me/login", json={"username": "  trimmed_user  ", "password": "password123"})

    assert response.status_code == 200
    assert "access_token" in response.json()
