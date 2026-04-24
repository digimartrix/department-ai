from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import Class, Teacher, UserRole
from tests.conftest import (
    auth_header_for_user,
    create_class_for_user,
    create_student_with_enrollment,
    create_user,
)


def test_chat_count_students_intent(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat", UserRole.TEACHER)
    clazz = create_class_for_user(db_session, teacher)
    create_student_with_enrollment(db_session, clazz)

    session_resp = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Count Chat"})
    assert session_resp.status_code == 200
    session_id = session_resp.json()["id"]

    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "count students"},
    )

    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "count_students"
    assert payload["tool_output"]["source"] == "database"


def test_chat_export_command_returns_download_link(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_export", UserRole.TEACHER)
    clazz = create_class_for_user(db_session, teacher, label="Y2-A")

    session_resp = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Export Chat"})
    assert session_resp.status_code == 200
    session_id = session_resp.json()["id"]

    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": f"/export {clazz.id}"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()

    assert payload["tool_output"]["intent"] == "export_class"
    assert payload["tool_output"]["source"] == "database"
    assert payload["tool_output"]["data"]["scope"]["class_id"] == str(clazz.id)
    assert payload["tool_output"]["data"]["download_url"].startswith("http")


def test_chat_count_students_with_year_section_phrase(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_scope", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)

    create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-SCOPE-001")

    session_resp = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Scoped Count"})
    assert session_resp.status_code == 200
    session_id = session_resp.json()["id"]

    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "How many students are in year 3 section b?"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()

    assert payload["tool_output"]["intent"] == "count_students"
    assert payload["tool_output"]["data"]["count"] == 1
    assert payload["tool_output"]["data"]["scope"]["class_id"] == str(scoped_class.id)


def test_chat_count_students_with_cse_section_phrase(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_cse_phrase", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)
    create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-SCOPE-002")

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "CSE Phrase"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "How many students are there in 3rd yr cse b"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "count_students"
    assert payload["tool_output"]["data"]["count"] == 1
    assert payload["tool_output"]["data"]["scope"]["class_id"] == str(scoped_class.id)


def test_chat_count_students_with_scope_payload_defaults(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_scope_defaults", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)
    create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-SCOPE-003")

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Scoped Defaults"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "count students", "scope_year": 3, "scope_section": "B"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "count_students"
    assert payload["tool_output"]["data"]["count"] == 1
    assert payload["tool_output"]["data"]["scope"]["year_of_study"] == 3
    assert payload["tool_output"]["data"]["scope"]["section"] == "B"


def test_chat_student_lookup_returns_matched_student(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_lookup", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)
    student_model = create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-VENK-001")
    student_model.name = "Venkatesh R"
    db_session.commit()

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Lookup"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "details about student venkatesh r in 3rd yr cse b"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "student_lookup"
    assert payload["tool_output"]["data"]["match_count"] >= 1
    assert payload["tool_output"]["data"]["students"][0]["name"] == "Venkatesh R"


def test_chat_student_lookup_freeform_about_phrase_uses_scope(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_lookup_freeform", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)

    student_model = create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-VEDA-001")
    student_model.name = "Veda Sarathi V"
    db_session.commit()

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Lookup Freeform"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "tell me about veda sarathi", "scope_year": 3, "scope_section": "B"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "student_lookup"
    assert payload["tool_output"]["data"]["match_count"] >= 1
    assert payload["tool_output"]["data"]["students"][0]["name"] == "Veda Sarathi V"


def test_chat_student_lookup_partial_name_matches(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_lookup_partial", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)

    student_model = create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-VEDA-002")
    student_model.name = "Veda Sarathi V"
    db_session.commit()

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Lookup Partial"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "tell me about veda", "scope_year": 3, "scope_section": "B"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "student_lookup"
    assert payload["tool_output"]["data"]["match_count"] >= 1
    assert payload["tool_output"]["data"]["students"][0]["name"] == "Veda Sarathi V"


def test_chat_student_lookup_bare_name_with_scope(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_lookup_bare", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)

    student_model = create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-VEDA-003")
    student_model.name = "Veda Sarathi V"
    db_session.commit()

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Lookup Bare"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "veda sarathi", "scope_year": 3, "scope_section": "B"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "student_lookup"
    assert payload["tool_output"]["data"]["match_count"] >= 1
    assert payload["tool_output"]["data"]["students"][0]["name"] == "Veda Sarathi V"


def test_chat_list_students_who_all_phrase_with_scope(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_lookup_who_all", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)
    create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-LIST-001")

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Who All"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "who all are there in this class", "scope_year": 3, "scope_section": "B"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "list_students"
    assert payload["tool_output"]["data"]["scope"]["year_of_study"] == 3
    assert payload["tool_output"]["data"]["scope"]["section"] == "B"


def test_chat_count_students_strength_phrase_with_scope(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_lookup_strength", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)
    create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-COUNT-001")
    create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-COUNT-002")

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Strength"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "what is the total strength in this class", "scope_year": 3, "scope_section": "B"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "count_students"
    assert payload["tool_output"]["data"]["count"] == 2


def test_chat_list_students_names_phrase_supported(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_names", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)

    student_model = create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-NAME-001")
    student_model.name = "Arun K"
    db_session.commit()

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Names"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "can you tell me an individual name of an student", "scope_year": 3, "scope_section": "B"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "list_students"
    assert payload["tool_output"]["data"]["students"][0]["name"] == "Arun K"


def test_chat_export_typo_phrase_uses_scope_defaults(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_export_typo", UserRole.TEACHER)
    scoped_class = Class(
        academic_year="2025-2026",
        year_of_study=3,
        section="B",
        label="Y3-B",
        created_by_user_id=teacher.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(scoped_class)
    db_session.commit()
    db_session.refresh(scoped_class)
    create_student_with_enrollment(db_session, scoped_class, roll_no="CSE-EXPORT-001")

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Export Typo"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "/export this studnets details", "scope_year": 3, "scope_section": "B"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "export_class"
    assert payload["tool_output"]["data"]["scope"]["class_id"] == str(scoped_class.id)
    assert payload["tool_output"]["data"]["download_url"].startswith("http")


def test_chat_clear_and_delete_session(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_delete", UserRole.TEACHER)
    session_resp = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Delete Me"})
    assert session_resp.status_code == 200
    session_id = session_resp.json()["id"]

    send_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "list classes"},
    )
    assert send_resp.status_code == 200

    clear_resp = client.delete(f"/chat/sessions/{session_id}/messages", headers=auth_header_for_user(teacher))
    assert clear_resp.status_code == 200
    assert "Cleared" in clear_resp.json()["message"]

    list_resp = client.get(f"/chat/sessions/{session_id}/messages", headers=auth_header_for_user(teacher))
    assert list_resp.status_code == 200
    assert list_resp.json() == []

    delete_resp = client.delete(f"/chat/sessions/{session_id}", headers=auth_header_for_user(teacher))
    assert delete_resp.status_code == 200
    assert delete_resp.json()["message"] == "Chat session deleted"

    missing_resp = client.get(f"/chat/sessions/{session_id}/messages", headers=auth_header_for_user(teacher))
    assert missing_resp.status_code == 404


def test_chat_session_isolated_per_user(client, db_session: Session):
    teacher_one = create_user(db_session, "teacher_chat_iso_1", UserRole.TEACHER)
    teacher_two = create_user(db_session, "teacher_chat_iso_2", UserRole.TEACHER)

    session_resp = client.post("/chat/sessions", headers=auth_header_for_user(teacher_one), json={"title": "Private Session"})
    assert session_resp.status_code == 200
    session_id = session_resp.json()["id"]

    foreign_read = client.get(f"/chat/sessions/{session_id}/messages", headers=auth_header_for_user(teacher_two))
    assert foreign_read.status_code == 404

    foreign_clear = client.delete(f"/chat/sessions/{session_id}/messages", headers=auth_header_for_user(teacher_two))
    assert foreign_clear.status_code == 404

    foreign_delete = client.delete(f"/chat/sessions/{session_id}", headers=auth_header_for_user(teacher_two))
    assert foreign_delete.status_code == 404


def test_chat_hod_can_list_teachers(client, db_session: Session):
    hod = create_user(db_session, "hod_chat_teachers", UserRole.HOD)
    teacher_user = create_user(db_session, "teacher_chat_list_1", UserRole.TEACHER)
    teacher_two_user = create_user(db_session, "teacher_chat_list_2", UserRole.TEACHER)
    db_session.add_all(
        [
            Teacher(
                user_id=teacher_user.id,
                emp_id="EMP-CHAT-001",
                name="Rajesh Kumar",
                designation="Professor",
                phone="9000000001",
                email="rajesh.chat@example.com",
                department="CSE",
            ),
            Teacher(
                user_id=teacher_two_user.id,
                emp_id="EMP-CHAT-002",
                name="Nisha M",
                designation="AP",
                phone="9000000002",
                email="nisha.chat@example.com",
                department="CSE",
            ),
        ]
    )
    db_session.commit()

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(hod), json={"title": "Teacher List"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(hod),
        json={"message": "tell me details about the teachers list"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "list_teachers"
    assert payload["tool_output"]["data"]["count"] == 2
    assert payload["tool_output"]["data"]["teachers"][0]["name"] in {"Rajesh Kumar", "Nisha M"}


def test_chat_hod_teacher_lookup_by_name(client, db_session: Session):
    hod = create_user(db_session, "hod_chat_teacher_lookup", UserRole.HOD)
    teacher_user = create_user(db_session, "teacher_lookup_user", UserRole.TEACHER)
    db_session.add(
        Teacher(
            user_id=teacher_user.id,
            emp_id="EMP-CHAT-003",
            name="Veda Sarathi V",
            designation="AP",
            phone="9000000003",
            email="veda.chat@example.com",
            department="CSE",
        )
    )
    db_session.commit()

    session_id = client.post("/chat/sessions", headers=auth_header_for_user(hod), json={"title": "Teacher Lookup"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(hod),
        json={"message": "details about teacher veda sarathi"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "teacher_lookup"
    assert payload["tool_output"]["data"]["match_count"] == 1
    assert payload["tool_output"]["data"]["teachers"][0]["name"] == "Veda Sarathi V"


def test_chat_teacher_cannot_access_teacher_data(client, db_session: Session):
    teacher = create_user(db_session, "teacher_chat_no_teacher_access", UserRole.TEACHER)
    session_id = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "No Teacher Access"}).json()["id"]
    message_resp = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "list teachers"},
    )
    assert message_resp.status_code == 200
    payload = message_resp.json()
    assert payload["tool_output"]["intent"] == "list_teachers"
    assert "restricted to HOD" in payload["assistant_message"]["content"]
