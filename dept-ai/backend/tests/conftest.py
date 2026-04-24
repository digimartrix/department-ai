from __future__ import annotations

import uuid
from datetime import date
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.security import create_access_token, get_password_hash
from app.db import get_db
from app.main import app
from app.models import Base, Class, Enrollment, Student, User, UserRole


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def create_user(db: Session, username: str, role: UserRole, is_active: bool = True) -> User:
    user = User(
        username=username,
        role=role,
        password_hash=get_password_hash("password123"),
        is_active=is_active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def auth_header_for_user(user: User) -> dict[str, str]:
    token = create_access_token(str(user.id), expires_minutes=120)
    return {"Authorization": f"Bearer {token}"}


def create_class_for_user(db: Session, user: User, label: str = "A1") -> Class:
    clazz = Class(
        academic_year="2025-2026",
        year_of_study=2,
        section="A",
        label=label,
        created_by_user_id=user.id,
    )
    db.add(clazz)
    db.commit()
    db.refresh(clazz)
    return clazz


def create_student_with_enrollment(db: Session, clazz: Class, roll_no: str = "CSE001") -> Student:
    student = Student(
        roll_no=roll_no,
        name="Student One",
        year=2,
        section="A",
        email="s1@example.com",
        phone="9999999999",
        cgpa=8.5,
    )
    db.add(student)
    db.flush()

    enrollment = Enrollment(
        student_id=student.id,
        class_id=clazz.id,
        start_date=date.today(),
    )
    db.add(enrollment)
    db.commit()
    db.refresh(student)
    return student
