from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import UserRole
from tests.conftest import auth_header_for_user, create_user


def test_memory_summary_persists(client, db_session: Session):
    teacher = create_user(db_session, "teacher_memory", UserRole.TEACHER)

    session_resp = client.post("/chat/sessions", headers=auth_header_for_user(teacher), json={"title": "Memory Chat"})
    assert session_resp.status_code == 200
    session_id = session_resp.json()["id"]

    first_msg = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "list classes"},
    )
    assert first_msg.status_code == 200

    second_msg = client.post(
        f"/chat/sessions/{session_id}/messages",
        headers=auth_header_for_user(teacher),
        json={"message": "count students"},
    )
    assert second_msg.status_code == 200

    memory_resp = client.get(f"/chat/sessions/{session_id}/memory", headers=auth_header_for_user(teacher))
    assert memory_resp.status_code == 200
    assert "User:" in memory_resp.json()["summary"]
