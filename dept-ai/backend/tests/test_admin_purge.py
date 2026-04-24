from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import UserRole
from tests.conftest import auth_header_for_user, create_class_for_user, create_student_with_enrollment, create_user


def test_teacher_cannot_purge_data(client, db_session: Session):
    teacher = create_user(db_session, "teacher_no_purge", UserRole.TEACHER)

    response = client.post(
        "/admin/purge",
        headers=auth_header_for_user(teacher),
        json={"action": "students", "confirm_text": "DELETE"},
    )

    assert response.status_code == 403


def test_hod_can_purge_students_data(client, db_session: Session):
    hod = create_user(db_session, "hod_purge", UserRole.HOD)
    teacher = create_user(db_session, "teacher_with_data", UserRole.TEACHER)
    clazz = create_class_for_user(db_session, teacher)
    create_student_with_enrollment(db_session, clazz, roll_no="CSE999")

    before_resp = client.get("/students", headers=auth_header_for_user(hod))
    assert before_resp.status_code == 200
    assert len(before_resp.json()) == 1

    purge_resp = client.post(
        "/admin/purge",
        headers=auth_header_for_user(hod),
        json={"action": "students", "confirm_text": "DELETE"},
    )
    assert purge_resp.status_code == 200
    body = purge_resp.json()
    assert body["deleted"]["students"] == 1

    after_resp = client.get("/students", headers=auth_header_for_user(hod))
    assert after_resp.status_code == 200
    assert len(after_resp.json()) == 0
