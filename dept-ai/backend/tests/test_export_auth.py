from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.models import Enrollment, UserRole
from tests.conftest import (
    auth_header_for_user,
    create_class_for_user,
    create_student_with_enrollment,
    create_user,
)


def test_teacher_cannot_export_other_teacher_class(client, db_session: Session):
    teacher_one = create_user(db_session, "teacher_a", UserRole.TEACHER)
    teacher_two = create_user(db_session, "teacher_b", UserRole.TEACHER)

    class_two = create_class_for_user(db_session, teacher_two, label="B1")

    response = client.get(f"/import-export/export/{class_two.id}/token", headers=auth_header_for_user(teacher_one))

    assert response.status_code == 403


def test_export_download_returns_csv(client, db_session: Session):
    teacher = create_user(db_session, "teacher_export", UserRole.TEACHER)
    clazz = create_class_for_user(db_session, teacher)
    create_student_with_enrollment(db_session, clazz, roll_no="CSE777")

    token_resp = client.get(f"/import-export/export/{clazz.id}/token", headers=auth_header_for_user(teacher))
    assert token_resp.status_code == 200

    download_url = token_resp.json()["download_url"]
    parsed = urlparse(download_url)
    path = f"{parsed.path}?{parsed.query}"

    csv_resp = client.get(path)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "CSE777" in csv_resp.text


def test_export_deduplicates_student_with_multiple_active_enrollments(client, db_session: Session):
    teacher = create_user(db_session, "teacher_export_multi", UserRole.TEACHER)
    clazz = create_class_for_user(db_session, teacher)
    student = create_student_with_enrollment(db_session, clazz, roll_no="CSE888")

    # Create an additional active enrollment row for the same class/student with a different start date.
    db_session.add(
        Enrollment(
            student_id=student.id,
            class_id=clazz.id,
            start_date=date.today() - timedelta(days=30),
            end_date=date.today() + timedelta(days=30),
        )
    )
    db_session.commit()

    token_resp = client.get(f"/import-export/export/{clazz.id}/token", headers=auth_header_for_user(teacher))
    assert token_resp.status_code == 200

    download_url = token_resp.json()["download_url"]
    parsed = urlparse(download_url)
    path = f"{parsed.path}?{parsed.query}"
    csv_resp = client.get(path)
    assert csv_resp.status_code == 200
    assert csv_resp.text.count("CSE888") == 1
