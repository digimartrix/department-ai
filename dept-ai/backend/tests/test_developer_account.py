from __future__ import annotations

from sqlalchemy.orm import Session

from app.auth import dependencies as auth_dependencies
from app.models import Teacher, UserRole
from app.services.query_cache import invalidate_admin_stats_cache, invalidate_teachers_cache
from tests.conftest import auth_header_for_user, create_user


def test_developer_username_gets_elevated_access(client, db_session: Session):
    original_developer_usernames = auth_dependencies.settings.developer_usernames
    auth_dependencies.settings.developer_usernames = "veda7"
    try:
        developer_user = create_user(db_session, "veda7", UserRole.TEACHER)
        create_user(db_session, "teacher1", UserRole.TEACHER)

        me_resp = client.get("/me", headers=auth_header_for_user(developer_user))
        assert me_resp.status_code == 200
        assert me_resp.json()["role"] == "HOD"
        assert me_resp.json()["is_developer"] is True

        teachers_resp = client.get("/teachers", headers=auth_header_for_user(developer_user))
        assert teachers_resp.status_code == 200

        stats_resp = client.get("/admin/stats", headers=auth_header_for_user(developer_user))
        assert stats_resp.status_code == 200

        insights_resp = client.get("/admin/developer-insights", headers=auth_header_for_user(developer_user))
        assert insights_resp.status_code == 200
        assert "slow_requests_window_count" in insights_resp.json()
    finally:
        auth_dependencies.settings.developer_usernames = original_developer_usernames


def test_developer_account_cannot_be_disabled_or_deleted(client, db_session: Session):
    original_developer_usernames = auth_dependencies.settings.developer_usernames
    auth_dependencies.settings.developer_usernames = "veda7"
    try:
        hod = create_user(db_session, "hod_user", UserRole.HOD)
        developer_user = create_user(db_session, "veda7", UserRole.TEACHER)
        developer_teacher = Teacher(
            user_id=developer_user.id,
            emp_id="EMP-DEV-001",
            name="Veda Sarathi V",
            designation="AP",
            department="CSE",
        )
        db_session.add(developer_teacher)
        db_session.commit()
        db_session.refresh(developer_teacher)

        disable_resp = client.post(
            f"/teachers/{developer_teacher.id}/access",
            headers=auth_header_for_user(hod),
            json={"is_active": False},
        )
        assert disable_resp.status_code == 403

        delete_resp = client.delete(
            f"/teachers/{developer_teacher.id}",
            headers=auth_header_for_user(hod),
        )
        assert delete_resp.status_code == 403
    finally:
        auth_dependencies.settings.developer_usernames = original_developer_usernames


def test_non_developer_hod_cannot_access_developer_insights(client, db_session: Session):
    original_developer_usernames = auth_dependencies.settings.developer_usernames
    auth_dependencies.settings.developer_usernames = "veda7"
    try:
        hod = create_user(db_session, "hod_user_non_dev", UserRole.HOD)
        response = client.get("/admin/developer-insights", headers=auth_header_for_user(hod))
        assert response.status_code == 403
    finally:
        auth_dependencies.settings.developer_usernames = original_developer_usernames


def test_teacher_directory_excludes_developers_and_stats_exclude_count(client, db_session: Session):
    original_developer_usernames = auth_dependencies.settings.developer_usernames
    auth_dependencies.settings.developer_usernames = "veda7"
    try:
        hod = create_user(db_session, "hod_stats", UserRole.HOD)
        developer_user = create_user(db_session, "veda7", UserRole.TEACHER)
        faculty_user = create_user(db_session, "faculty1", UserRole.TEACHER)

        developer_teacher = Teacher(
            user_id=developer_user.id,
            emp_id="EMP-DEV-UI",
            name="Developer User",
            designation="AP",
            department="CSE",
        )
        faculty_teacher = Teacher(
            user_id=faculty_user.id,
            emp_id="EMP-FAC-001",
            name="Faculty User",
            designation="AP",
            department="CSE",
        )
        db_session.add(developer_teacher)
        db_session.add(faculty_teacher)
        db_session.commit()
        invalidate_teachers_cache()
        invalidate_admin_stats_cache()

        teachers_resp = client.get("/teachers", headers=auth_header_for_user(hod))
        assert teachers_resp.status_code == 200
        usernames = [row["user"]["username"] for row in teachers_resp.json()]
        assert "faculty1" in usernames
        assert "veda7" not in usernames

        dev_resp = client.get("/teachers/developers", headers=auth_header_for_user(hod))
        assert dev_resp.status_code == 200
        dev_usernames = [row["user"]["username"] for row in dev_resp.json()]
        assert "veda7" in dev_usernames
        assert "faculty1" not in dev_usernames

        stats_resp = client.get("/admin/stats", headers=auth_header_for_user(hod))
        assert stats_resp.status_code == 200
        assert stats_resp.json()["teachers"] == 1
    finally:
        auth_dependencies.settings.developer_usernames = original_developer_usernames
