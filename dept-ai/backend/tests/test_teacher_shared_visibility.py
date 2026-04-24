from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import UserRole
from tests.conftest import (
    auth_header_for_user,
    create_class_for_user,
    create_student_with_enrollment,
    create_user,
)


def test_teacher_sees_hod_classes_but_not_other_teacher_classes(client, db_session: Session):
    hod = create_user(db_session, "hod_shared_scope", UserRole.HOD)
    teacher_a = create_user(db_session, "teacher_shared_a", UserRole.TEACHER)
    teacher_b = create_user(db_session, "teacher_shared_b", UserRole.TEACHER)

    hod_class = create_class_for_user(db_session, hod, label="HOD-A")
    own_class = create_class_for_user(db_session, teacher_a, label="T-A")
    other_teacher_class = create_class_for_user(db_session, teacher_b, label="T-B")

    response = client.get("/classes", headers=auth_header_for_user(teacher_a))
    assert response.status_code == 200

    class_ids = {item["id"] for item in response.json()}
    assert str(hod_class.id) in class_ids
    assert str(own_class.id) in class_ids
    assert str(other_teacher_class.id) not in class_ids


def test_teacher_can_read_students_from_hod_class(client, db_session: Session):
    hod = create_user(db_session, "hod_students_scope", UserRole.HOD)
    teacher = create_user(db_session, "teacher_students_scope", UserRole.TEACHER)
    hod_class = create_class_for_user(db_session, hod, label="HOD-STUD")
    student = create_student_with_enrollment(db_session, hod_class, roll_no="HODVIS001")

    response = client.get(f"/students?class_id={hod_class.id}", headers=auth_header_for_user(teacher))
    assert response.status_code == 200
    roll_numbers = {item["roll_no"] for item in response.json()}
    assert student.roll_no in roll_numbers


def test_teacher_can_export_hod_class(client, db_session: Session):
    hod = create_user(db_session, "hod_export_scope", UserRole.HOD)
    teacher = create_user(db_session, "teacher_export_scope", UserRole.TEACHER)
    hod_class = create_class_for_user(db_session, hod, label="HOD-EXP")
    create_student_with_enrollment(db_session, hod_class, roll_no="HODEXP001")

    response = client.get(f"/import-export/export/{hod_class.id}/token", headers=auth_header_for_user(teacher))
    assert response.status_code == 200
    payload = response.json()
    assert "download_url" in payload
    assert "token=" in payload["download_url"]
