from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.models import UserRole
from tests.conftest import auth_header_for_user, create_user


def test_hod_can_import_teachers_from_csv(client, db_session: Session):
    hod = create_user(db_session, "hod_import_teachers", UserRole.HOD)

    csv_content = (
        "emp id,username,password,name,designation,email,phone,is active\n"
        "T001,teacher_bulk_1,StrongPass123,Jane Doe,Assistant Professor,jane@example.com,9876543210,true\n"
    )

    response = client.post(
        "/teachers/import",
        headers=auth_header_for_user(hod),
        files={"file": ("teachers.csv", csv_content, "text/csv")},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["processed_rows"] == 1
    assert result["created_teachers"] == 1
    assert result["updated_teachers"] == 0
    assert result["errors"] == []

    list_resp = client.get("/teachers", headers=auth_header_for_user(hod))
    assert list_resp.status_code == 200
    teachers = list_resp.json()
    assert len(teachers) == 1
    assert teachers[0]["emp_id"] == "T001"


def test_hod_can_import_teacher_sheet_without_manual_columns(client, db_session: Session):
    hod = create_user(db_session, "hod_import_teachers_sheet", UserRole.HOD)

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["", "", "", "", "", "", "", ""])
    sheet.append(["S.No", "Roll number", "First Nme", "Last Name", "Salvation", "Gender", "Mail ID", "Mobile number"])
    sheet.append([1, "", "B Rajesh", "Kumar", "Dr", "Male", "hod.cse@dsce.ac.in", "9789654092.0"])

    buffer = BytesIO()
    workbook.save(buffer)
    payload = buffer.getvalue()

    response = client.post(
        "/teachers/import",
        headers=auth_header_for_user(hod),
        files={"file": ("teachers_sheet.xlsx", payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["processed_rows"] == 1
    assert body["created_teachers"] == 1
    assert body["errors"] == []

    list_resp = client.get("/teachers", headers=auth_header_for_user(hod))
    assert list_resp.status_code == 200
    teachers = list_resp.json()
    assert len(teachers) == 1
    assert teachers[0]["name"] == "B Rajesh Kumar"
    assert teachers[0]["designation"] == "Dr"
    assert teachers[0]["emp_id"].startswith("EMP-")


def test_import_update_does_not_auto_change_existing_username(client, db_session: Session):
    hod = create_user(db_session, "hod_username_stability", UserRole.HOD)

    create_resp = client.post(
        "/teachers",
        headers=auth_header_for_user(hod),
        json={
            "username": "stable.teacher",
            "password": "StrongPass123",
            "emp_id": "EMP-STABLE-1",
            "name": "Stable Teacher",
            "designation": "AP",
            "email": "stable@college.edu",
        },
    )
    assert create_resp.status_code == 200

    import_csv = (
        "emp id,name,designation,email\n"
        "EMP-STABLE-1,Stable Teacher,AP,changed-address@college.edu\n"
    )
    import_resp = client.post(
        "/teachers/import",
        headers=auth_header_for_user(hod),
        files={"file": ("teachers.csv", import_csv, "text/csv")},
    )
    assert import_resp.status_code == 200
    body = import_resp.json()
    assert body["updated_teachers"] == 1
    assert body["errors"] == []

    teacher_login = client.post(
        "/me/login",
        json={"username": "stable.teacher", "password": "StrongPass123"},
    )
    assert teacher_login.status_code == 200
