from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import UserRole
from tests.conftest import auth_header_for_user, create_user


def test_bulk_generate_classes_by_year_and_sections(client, db_session: Session):
    teacher = create_user(db_session, "teacher_bulk_cls", UserRole.TEACHER)

    payload = {
        "academic_year": "2025-2026",
        "years": [1, 2, 3, 4],
        "sections": ["A", "B", "C", "D"],
        "label_prefix": "CSE",
    }

    first = client.post("/classes/bulk-generate", headers=auth_header_for_user(teacher), json=payload)
    assert first.status_code == 200
    body = first.json()
    assert body["created_count"] == 16
    assert body["existing_count"] == 0

    second = client.post("/classes/bulk-generate", headers=auth_header_for_user(teacher), json=payload)
    assert second.status_code == 200
    body2 = second.json()
    assert body2["created_count"] == 0
    assert body2["existing_count"] == 16

    classes_resp = client.get("/classes", headers=auth_header_for_user(teacher))
    assert classes_resp.status_code == 200
    assert len(classes_resp.json()) == 16


def test_create_class_rejects_duplicate_year_section_slot(client, db_session: Session):
    teacher = create_user(db_session, "teacher_single_cls", UserRole.TEACHER)

    first = client.post(
        "/classes",
        headers=auth_header_for_user(teacher),
        json={
            "academic_year": "2025-2026",
            "year_of_study": 3,
            "section": "B",
            "label": "Y3-B",
        },
    )
    assert first.status_code == 200

    duplicate = client.post(
        "/classes",
        headers=auth_header_for_user(teacher),
        json={
            "academic_year": "2025-2026",
            "year_of_study": 3,
            "section": "B",
            "label": "OTHER-LABEL",
        },
    )
    assert duplicate.status_code == 409
    assert "already exists" in duplicate.json()["detail"]


def test_create_class_without_label_is_allowed(client, db_session: Session):
    teacher = create_user(db_session, "teacher_no_label", UserRole.TEACHER)

    response = client.post(
        "/classes",
        headers=auth_header_for_user(teacher),
        json={
            "academic_year": "2025-2026",
            "year_of_study": 1,
            "section": "A",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["label"] == "Y1-A"


def test_bulk_generate_rejects_year_outside_1_to_4(client, db_session: Session):
    teacher = create_user(db_session, "teacher_bulk_invalid", UserRole.TEACHER)

    response = client.post(
        "/classes/bulk-generate",
        headers=auth_header_for_user(teacher),
        json={
            "academic_year": "2025-2026",
            "years": [1, 5],
            "sections": ["A"],
            "label_prefix": "CSE",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Years must be between 1 and 4"


def test_class_can_be_reassigned_to_another_year(client, db_session: Session):
    teacher = create_user(db_session, "teacher_reassign", UserRole.TEACHER)

    create_resp = client.post(
        "/classes",
        headers=auth_header_for_user(teacher),
        json={
            "academic_year": "2025-2026",
            "year_of_study": 2,
            "section": "B",
        },
    )
    assert create_resp.status_code == 200
    class_id = create_resp.json()["id"]

    update_resp = client.patch(
        f"/classes/{class_id}",
        headers=auth_header_for_user(teacher),
        json={
            "academic_year": "2026-2027",
            "year_of_study": 3,
            "section": "C",
        },
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["academic_year"] == "2026-2027"
    assert updated["year_of_study"] == 3
    assert updated["section"] == "C"
    assert updated["label"] == "Y3-C"


def test_delete_all_classes_for_teacher_scope(client, db_session: Session):
    teacher = create_user(db_session, "teacher_delete_all", UserRole.TEACHER)

    client.post(
        "/classes",
        headers=auth_header_for_user(teacher),
        json={"academic_year": "2025-2026", "year_of_study": 1, "section": "A"},
    )
    client.post(
        "/classes",
        headers=auth_header_for_user(teacher),
        json={"academic_year": "2025-2026", "year_of_study": 2, "section": "B"},
    )

    delete_resp = client.delete("/classes", headers=auth_header_for_user(teacher))
    assert delete_resp.status_code == 200
    assert delete_resp.json()["deleted_classes"] == 2

    classes_resp = client.get("/classes", headers=auth_header_for_user(teacher))
    assert classes_resp.status_code == 200
    assert classes_resp.json() == []
