from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Class, Enrollment, Student, Teacher, User, UserRole
from tests.conftest import auth_header_for_user, create_class_for_user, create_student_with_enrollment, create_user


def test_hod_can_delete_teacher_account_and_owned_classes(client, db_session: Session):
    hod = create_user(db_session, "hod_delete_teacher", UserRole.HOD)
    teacher_user = create_user(db_session, "teacher_to_delete", UserRole.TEACHER)

    teacher = Teacher(
        user_id=teacher_user.id,
        emp_id="EMP-DEL-001",
        name="Teacher Delete",
        designation="AP",
        department="CSE",
    )
    db_session.add(teacher)
    db_session.commit()
    db_session.refresh(teacher)

    clazz = create_class_for_user(db_session, teacher_user, label="Y2-A")
    student = create_student_with_enrollment(db_session, clazz, roll_no="CSEDEL001")

    response = client.delete(f"/teachers/{teacher.id}", headers=auth_header_for_user(hod))
    assert response.status_code == 200
    assert "Teacher account deleted" in response.json()["message"]

    assert db_session.scalar(select(Teacher).where(Teacher.id == teacher.id)) is None
    assert db_session.scalar(select(User).where(User.id == teacher_user.id)) is None
    assert db_session.scalar(select(Class).where(Class.id == clazz.id)) is None
    assert db_session.scalar(select(Enrollment).where(Enrollment.class_id == clazz.id)) is None
    assert db_session.scalar(select(Student).where(Student.id == student.id)) is not None


def test_teacher_cannot_delete_teacher_account(client, db_session: Session):
    teacher_actor = create_user(db_session, "teacher_delete_actor", UserRole.TEACHER)
    teacher_target_user = create_user(db_session, "teacher_delete_target", UserRole.TEACHER)

    teacher_target = Teacher(
        user_id=teacher_target_user.id,
        emp_id="EMP-DEL-002",
        name="Teacher Target",
        designation="AP",
        department="CSE",
    )
    db_session.add(teacher_target)
    db_session.commit()
    db_session.refresh(teacher_target)

    response = client.delete(f"/teachers/{teacher_target.id}", headers=auth_header_for_user(teacher_actor))
    assert response.status_code == 403
