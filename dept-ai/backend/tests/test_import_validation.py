from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import UserRole
from tests.conftest import auth_header_for_user, create_class_for_user, create_student_with_enrollment, create_user


def test_import_reports_row_errors(client, db_session: Session):
    teacher = create_user(db_session, "teacher_import", UserRole.TEACHER)

    # Missing required "name" column on purpose.
    csv_content = "roll_no,year,section,cgpa\nCSE101,2,A,8.1\n"
    response = client.post(
        "/import-export/import/students",
        headers=auth_header_for_user(teacher),
        files={"file": ("students.csv", csv_content, "text/csv")},
        data={
            "academic_year": "2025-2026",
            "year_of_study": "2",
            "section": "A",
            "class_label": "A1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["processed_rows"] == 1
    assert len(payload["errors"]) == 1
    assert "Missing required columns" in payload["errors"][0]["message"]


def test_import_skips_template_rows_without_roll_number(client, db_session: Session):
    teacher = create_user(db_session, "teacher_skip_rows", UserRole.TEACHER)

    csv_content = (
        "roll_no,name,designation,gender\n"
        "CSE101,Student One,MR,M\n"
        ",S,MS,F\n"
        ",R,MR,M\n"
    )
    response = client.post(
        "/import-export/import/students",
        headers=auth_header_for_user(teacher),
        files={"file": ("students.csv", csv_content, "text/csv")},
        data={
            "academic_year": "2025-2026",
            "year_of_study": "2",
            "section": "A",
            "class_label": "A1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["processed_rows"] == 1
    assert payload["created_students"] == 1
    assert payload["updated_students"] == 0
    assert payload["enrollments_created"] == 1
    assert payload["errors"] == []


def test_student_import_is_idempotent_for_same_sheet(client, db_session: Session):
    teacher = create_user(db_session, "teacher_idempotent", UserRole.TEACHER)
    csv_content = "roll_no,name,year,section,cgpa\nCSE101,Student One,2,A,8.1\n"

    first = client.post(
        "/import-export/import/students",
        headers=auth_header_for_user(teacher),
        files={"file": ("students.csv", csv_content, "text/csv")},
        data={
            "academic_year": "2025-2026",
            "year_of_study": "2",
            "section": "A",
            "class_label": "A1",
        },
    )
    assert first.status_code == 200
    first_payload = first.json()
    assert first_payload["created_students"] == 1
    assert first_payload["enrollments_created"] == 1
    assert first_payload["updated_students"] == 0

    second = client.post(
        "/import-export/import/students",
        headers=auth_header_for_user(teacher),
        files={"file": ("students.csv", csv_content, "text/csv")},
        data={
            "academic_year": "2025-2026",
            "year_of_study": "2",
            "section": "A",
            "class_label": "A1",
        },
    )
    assert second.status_code == 200
    second_payload = second.json()
    assert second_payload["created_students"] == 0
    assert second_payload["updated_students"] == 0
    assert second_payload["enrollments_created"] == 0
    assert second_payload["errors"] == []


def test_teacher_import_cannot_take_student_from_other_teacher_scope(client, db_session: Session):
    teacher_one = create_user(db_session, "teacher_scope_one", UserRole.TEACHER)
    teacher_two = create_user(db_session, "teacher_scope_two", UserRole.TEACHER)

    class_one = create_class_for_user(db_session, teacher_one, label="A1")
    create_student_with_enrollment(db_session, class_one, roll_no="CSE999")

    response = client.post(
        "/import-export/import/students",
        headers=auth_header_for_user(teacher_two),
        files={"file": ("students.csv", "roll_no,name\nCSE999,Someone Else\n", "text/csv")},
        data={
            "academic_year": "2025-2026",
            "year_of_study": "2",
            "section": "A",
            "class_label": "A1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["created_students"] == 0
    assert payload["updated_students"] == 0
    assert payload["enrollments_created"] == 0
    assert len(payload["errors"]) == 1
    assert "belongs to another teacher scope" in payload["errors"][0]["message"]
