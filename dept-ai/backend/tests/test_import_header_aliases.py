from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.models import UserRole
from tests.conftest import auth_header_for_user, create_user


def test_import_xlsx_with_shifted_header_and_aliases(client, db_session: Session):
    teacher = create_user(db_session, "teacher_alias", UserRole.TEACHER)

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["", "", "", "", "Mr/Mrs", "", "", "", ""])
    sheet.append(["S.No", "Register number", "First Nme", "Last Name", "Salvation", "Gender", "Mail ID", "Mobile number", "DOB"])
    sheet.append([1, "721923104002.0", "AATHI SURYA JEE.S", "S", "MR", "M", "aathi@example.com", "9994835002.0", "20-09-2005"])

    buffer = BytesIO()
    workbook.save(buffer)
    payload = buffer.getvalue()

    response = client.post(
        "/import-export/import/students",
        headers=auth_header_for_user(teacher),
        files={"file": ("students_alias.xlsx", payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={
            "academic_year": "2023-2027",
            "year_of_study": "3",
            "section": "B",
            "class_label": "CSE",
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["processed_rows"] == 1
    assert result["created_students"] == 1
    assert result["errors"] == []
