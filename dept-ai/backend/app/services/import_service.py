from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import date
from typing import TypedDict

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.auth.security import get_password_hash
from app.config import get_settings
from app.models import Class, Enrollment, Student, Teacher, User, UserRole
from app.rbac.class_scope import teacher_visible_class_filter
from app.schemas import ImportResult, ImportRowError, TeacherImportResult
from app.utils.csv_excel import parse_tabular_file

REQUIRED_COLUMNS = ["roll_no", "name"]


class _NormalizedStudentRow(TypedDict):
    row_index: int
    roll_no: str
    name: str
    year: int
    section: str
    cgpa: float | None
    email: str | None
    phone: str | None
    department: str


@dataclass
class ImportTags:
    academic_year: str
    year_of_study: int
    section: str
    class_label: str


def _get_or_create_class(
    db: Session,
    actor: User,
    tags: ImportTags,
    class_id: uuid.UUID | None = None,
) -> Class:
    if class_id is not None:
        stmt = select(Class).where(Class.id == class_id)
        if actor.role == UserRole.TEACHER:
            stmt = stmt.where(teacher_visible_class_filter(actor.id))
        clazz = db.scalar(stmt)
        if clazz is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access to the selected class")
        return clazz

    class_rows = db.execute(
        select(Class, User.role)
        .join(User, User.id == Class.created_by_user_id)
        .where(
            and_(
                Class.academic_year == tags.academic_year,
                Class.year_of_study == tags.year_of_study,
                Class.section == tags.section,
                Class.label == tags.class_label,
            )
        )
    ).all()

    clazz: Class | None = None
    if class_rows:
        if actor.role == UserRole.TEACHER:
            # Prefer the shared HOD class when available so all teachers write into the same class group.
            for existing_class, creator_role in class_rows:
                if creator_role == UserRole.HOD:
                    clazz = existing_class
                    break
            if clazz is None:
                for existing_class, _creator_role in class_rows:
                    if existing_class.created_by_user_id == actor.id:
                        clazz = existing_class
                        break
        else:
            for existing_class, _creator_role in class_rows:
                if existing_class.created_by_user_id == actor.id:
                    clazz = existing_class
                    break
            if clazz is None:
                clazz = class_rows[0][0]

    if clazz is None:
        clazz = Class(
            academic_year=tags.academic_year,
            year_of_study=tags.year_of_study,
            section=tags.section,
            label=tags.class_label,
            created_by_user_id=actor.id,
        )
        db.add(clazz)
        db.flush()
    return clazz


def _extract_row_number(row: dict[str, str], fallback: int) -> int:
    try:
        return int(row.get("__row_num__", str(fallback)))
    except ValueError:
        return fallback


def _normalize_roll_no(value: str) -> str:
    roll_no = value.strip()
    if re.fullmatch(r"\d+\.0+", roll_no):
        return roll_no.split(".", maxsplit=1)[0]
    return roll_no


def _parse_int_like(value: str | None) -> int | None:
    if value is None:
        return None

    text = value.strip()
    if not text:
        return None

    if re.fullmatch(r"\d+(\.0+)?", text):
        return int(float(text))

    match = re.search(r"\d+", text)
    if match:
        return int(match.group())

    return None


def _normalize_phone(value: str | None) -> str | None:
    if value is None:
        return None

    phone = value.strip()
    if not phone:
        return None

    if re.fullmatch(r"\d+\.0+", phone):
        return phone.split(".", maxsplit=1)[0]

    return phone


def _should_skip_missing_roll_row(row: dict[str, str]) -> bool:
    roll_no = _normalize_roll_no(row.get("roll_no", ""))
    if roll_no:
        return False

    # Some sheets include trailing style/template rows without register numbers.
    # Skip those rows unless they carry stronger student identifiers.
    has_secondary_student_data = any(
        [
            _value_or_none(row.get("email")) is not None,
            _normalize_phone(row.get("phone")) is not None,
            _parse_int_like(row.get("year")) is not None,
            _value_or_none(row.get("section")) is not None,
            _value_or_none(row.get("cgpa")) is not None,
        ]
    )
    return not has_secondary_student_data


def _parse_bool_like(value: str | None) -> bool | None:
    if value is None:
        return None

    text = value.strip().lower()
    if not text:
        return None

    if text in {"1", "true", "yes", "y", "active", "enabled"}:
        return True
    if text in {"0", "false", "no", "n", "inactive", "disabled"}:
        return False
    return None


def _value_or_none(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _slug_alnum(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "", value or "")
    return cleaned


def _derive_emp_id(row: dict[str, str], row_index: int) -> str:
    direct = _value_or_none(row.get("emp_id"))
    if direct:
        return direct

    email = _value_or_none(row.get("email"))
    if email and "@" in email:
        local = email.split("@", maxsplit=1)[0]
        local_slug = _slug_alnum(local).upper()
        if local_slug:
            return f"EMP-{local_slug}"

    phone = _value_or_none(row.get("phone"))
    if phone:
        phone_digits = re.sub(r"\D+", "", phone)
        if phone_digits:
            return f"EMP-{phone_digits[-6:]}"

    return f"EMP-ROW-{row_index}"


def _normalize_username_base(value: str) -> str:
    candidate = re.sub(r"[^a-zA-Z0-9._-]+", "", (value or "").strip().lower())
    return candidate


def _derive_username(row: dict[str, str], emp_id: str, db: Session, exclude_user_id: uuid.UUID | None = None) -> str:
    direct = _value_or_none(row.get("username"))
    if direct:
        base = _normalize_username_base(direct)
    else:
        email = _value_or_none(row.get("email"))
        if email and "@" in email:
            base = _normalize_username_base(email.split("@", maxsplit=1)[0])
        else:
            base = _normalize_username_base(emp_id)

    if len(base) < 3:
        base = f"teacher{_slug_alnum(emp_id).lower()}"[:24] or "teacheruser"

    candidate = base
    suffix = 2
    while True:
        existing = db.scalar(select(User).where(User.username == candidate))
        if existing is None or (exclude_user_id is not None and existing.id == exclude_user_id):
            return candidate
        candidate = f"{base}{suffix}"
        suffix += 1


def _students_with_other_teacher_scope(
    db: Session,
    student_ids: list[uuid.UUID],
    teacher_user_id: uuid.UUID,
) -> set[uuid.UUID]:
    if not student_ids:
        return set()

    rows = db.execute(
        select(Enrollment.student_id)
        .join(Class, Class.id == Enrollment.class_id)
        .join(User, User.id == Class.created_by_user_id)
        .where(Enrollment.student_id.in_(student_ids))
        .where(User.role == UserRole.TEACHER)
        .where(Class.created_by_user_id != teacher_user_id)
        .distinct()
    ).scalars()

    return {student_id for student_id in rows}


def _active_enrollment_student_ids_for_class(
    db: Session,
    class_id: uuid.UUID,
    student_ids: list[uuid.UUID],
) -> set[uuid.UUID]:
    if not student_ids:
        return set()

    rows = db.execute(
        select(Enrollment.student_id).where(
            and_(
                Enrollment.class_id == class_id,
                Enrollment.student_id.in_(student_ids),
                or_(Enrollment.end_date.is_(None), Enrollment.end_date >= date.today()),
            )
        )
    ).scalars()

    return {student_id for student_id in rows}


def import_students(
    db: Session,
    actor: User,
    filename: str,
    file_bytes: bytes,
    tags: ImportTags,
    class_id: uuid.UUID | None = None,
) -> ImportResult:
    rows = parse_tabular_file(filename=filename, file_bytes=file_bytes)
    clazz = _get_or_create_class(db, actor, tags, class_id=class_id)

    errors: list[ImportRowError] = []
    created_students = 0
    updated_students = 0
    enrollments_created = 0
    processed_rows = 0
    seen_roll_numbers: set[str] = set()
    normalized_rows: list[_NormalizedStudentRow] = []

    if not rows:
        errors.append(
            ImportRowError(
                row=1,
                message=(
                    "No data rows detected. Ensure the sheet has a header row with roll/register number and name "
                    "columns."
                ),
            )
        )

    for fallback_index, row in enumerate(rows, start=2):
        row_index = _extract_row_number(row, fallback=fallback_index)

        roll_no = _normalize_roll_no(row.get("roll_no", ""))
        name = row.get("name", "").strip()

        if not roll_no and _should_skip_missing_roll_row(row):
            continue

        processed_rows += 1
        missing = [col for col in REQUIRED_COLUMNS if (roll_no if col == "roll_no" else name) == ""]
        if missing:
            errors.append(ImportRowError(row=row_index, message=f"Missing required columns: {', '.join(missing)}"))
            continue
        if roll_no in seen_roll_numbers:
            errors.append(ImportRowError(row=row_index, message=f"Duplicate roll_no in uploaded sheet: {roll_no}"))
            continue
        seen_roll_numbers.add(roll_no)

        year = _parse_int_like(row.get("year")) or tags.year_of_study
        section = (row.get("section") or tags.section).strip()

        if year is None:
            errors.append(ImportRowError(row=row_index, message="Missing or invalid year value"))
            continue
        if not section:
            errors.append(ImportRowError(row=row_index, message="Missing section value"))
            continue

        try:
            cgpa = float(row["cgpa"]) if row.get("cgpa") not in (None, "") else None
        except ValueError:
            errors.append(ImportRowError(row=row_index, message="Invalid numeric value for cgpa"))
            continue

        email = _value_or_none(row.get("email"))
        phone = _normalize_phone(row.get("phone"))
        department = _value_or_none(row.get("department")) or "CSE"
        normalized_rows.append(
            _NormalizedStudentRow(
                row_index=row_index,
                roll_no=roll_no,
                name=name,
                year=year,
                section=section,
                cgpa=cgpa,
                email=email,
                phone=phone,
                department=department,
            )
        )

    existing_students = (
        db.execute(select(Student).where(Student.roll_no.in_([row["roll_no"] for row in normalized_rows])))
        .scalars()
        .all()
    )
    existing_by_roll_no = {student.roll_no: student for student in existing_students}

    restricted_student_ids: set[uuid.UUID] = set()
    if actor.role == UserRole.TEACHER and existing_students:
        restricted_student_ids = _students_with_other_teacher_scope(
            db,
            [student.id for student in existing_students],
            actor.id,
        )

    active_enrollment_student_ids = _active_enrollment_student_ids_for_class(
        db,
        clazz.id,
        [student.id for student in existing_students],
    )
    new_students: list[Student] = []

    for row in normalized_rows:
        student = existing_by_roll_no.get(row["roll_no"])
        if student is None:
            student = Student(
                roll_no=row["roll_no"],
                name=row["name"],
                year=row["year"],
                section=row["section"],
                email=row["email"],
                phone=row["phone"],
                cgpa=row["cgpa"],
                department=row["department"],
            )
            db.add(student)
            new_students.append(student)
            created_students += 1
            continue

        if actor.role == UserRole.TEACHER and student.id in restricted_student_ids:
            errors.append(
                ImportRowError(
                    row=row["row_index"],
                    message=f"roll_no {row['roll_no']} belongs to another teacher scope and cannot be imported here",
                )
            )
            continue

        changed = False
        if student.name != row["name"]:
            student.name = row["name"]
            changed = True
        if student.year != row["year"]:
            student.year = row["year"]
            changed = True
        if student.section != row["section"]:
            student.section = row["section"]
            changed = True
        if student.email != row["email"]:
            student.email = row["email"]
            changed = True
        if student.phone != row["phone"]:
            student.phone = row["phone"]
            changed = True
        if student.cgpa != row["cgpa"]:
            student.cgpa = row["cgpa"]
            changed = True
        if student.department != row["department"]:
            student.department = row["department"]
            changed = True

        if changed:
            updated_students += 1

        if student.id not in active_enrollment_student_ids:
            db.add(
                Enrollment(
                    student_id=student.id,
                    class_id=clazz.id,
                    start_date=date.today(),
                    end_date=None,
                )
            )
            active_enrollment_student_ids.add(student.id)
            enrollments_created += 1

    if new_students:
        db.flush()
        for student in new_students:
            db.add(
                Enrollment(
                    student_id=student.id,
                    class_id=clazz.id,
                    start_date=date.today(),
                    end_date=None,
                )
            )
            enrollments_created += 1

    return ImportResult(
        class_id=clazz.id,
        processed_rows=processed_rows,
        created_students=created_students,
        updated_students=updated_students,
        enrollments_created=enrollments_created,
        errors=errors,
    )


def import_teachers(
    db: Session,
    filename: str,
    file_bytes: bytes,
) -> TeacherImportResult:
    rows = parse_tabular_file(filename=filename, file_bytes=file_bytes)
    settings = get_settings()

    errors: list[ImportRowError] = []
    created_teachers = 0
    updated_teachers = 0
    passwords_reset = 0
    seen_emp_ids: dict[str, int] = {}
    seen_emails: dict[str, int] = {}

    if not rows:
        errors.append(
            ImportRowError(
                row=1,
                message=(
                    "No teacher rows detected. Ensure the header row has at least emp id, name, and designation columns."
                ),
            )
        )

    for fallback_index, row in enumerate(rows, start=2):
        row_index = _extract_row_number(row, fallback=fallback_index)

        raw_emp_id = _value_or_none(row.get("emp_id"))
        emp_id = _derive_emp_id(row=row, row_index=row_index)
        name = row.get("name", "").strip()
        designation = (row.get("designation") or "").strip() or "Faculty"
        email = _value_or_none(row.get("email"))
        phone = _normalize_phone(row.get("phone"))
        department = (row.get("department") or "CSE").strip() or "CSE"
        is_active = _parse_bool_like(row.get("is_active"))
        supplied_username = _value_or_none(row.get("username"))

        missing = []
        if not name:
            missing.append("name")
        if missing:
            errors.append(ImportRowError(row=row_index, message=f"Missing required columns: {', '.join(missing)}"))
            continue
        if emp_id in seen_emp_ids:
            errors.append(
                ImportRowError(
                    row=row_index,
                    message=f"Duplicate emp_id in uploaded sheet: {emp_id} (first seen at row {seen_emp_ids[emp_id]})",
                )
            )
            continue
        seen_emp_ids[emp_id] = row_index
        if email is not None:
            email_key = email.lower()
            if email_key in seen_emails:
                errors.append(
                    ImportRowError(
                        row=row_index,
                        message=f"Duplicate email in uploaded sheet: {email} (first seen at row {seen_emails[email_key]})",
                    )
                )
                continue
            seen_emails[email_key] = row_index

        teacher = db.scalar(select(Teacher).where(Teacher.emp_id == emp_id))
        if teacher is None and email is not None:
            teacher = db.scalar(select(Teacher).where(Teacher.email == email))

        if teacher is None:
            if email is not None:
                email_conflict = db.scalar(select(Teacher).where(Teacher.email == email))
                if email_conflict is not None:
                    errors.append(ImportRowError(row=row_index, message=f"Teacher email already exists: {email}"))
                    continue

            username = _derive_username(row=row, emp_id=emp_id, db=db)
            password = _value_or_none(row.get("password")) or settings.teacher_default_password

            user = User(
                username=username,
                role=UserRole.TEACHER,
                password_hash=get_password_hash(password),
                is_active=True if is_active is None else is_active,
            )
            db.add(user)
            db.flush()

            teacher = Teacher(
                user_id=user.id,
                emp_id=emp_id,
                name=name,
                designation=designation,
                phone=phone,
                email=email,
                department=department,
            )
            db.add(teacher)
            created_teachers += 1
            continue

        user = db.scalar(select(User).where(User.id == teacher.user_id))
        if user is None:
            errors.append(ImportRowError(row=row_index, message=f"Missing user for emp_id {emp_id}"))
            continue

        changed = False

        # Do not auto-mutate usernames during updates unless explicitly provided.
        if supplied_username:
            desired_username = _derive_username(row=row, emp_id=teacher.emp_id, db=db, exclude_user_id=user.id)
            if desired_username and desired_username != user.username:
                user.username = desired_username
                changed = True

        if raw_emp_id and raw_emp_id != teacher.emp_id:
            emp_conflict = db.scalar(select(Teacher).where(Teacher.emp_id == raw_emp_id, Teacher.id != teacher.id))
            if emp_conflict is not None:
                errors.append(ImportRowError(row=row_index, message=f"Employee ID already exists: {raw_emp_id}"))
                continue
            teacher.emp_id = raw_emp_id
            changed = True

        if email is not None and email != teacher.email:
            email_conflict = db.scalar(select(Teacher).where(Teacher.email == email, Teacher.id != teacher.id))
            if email_conflict is not None:
                errors.append(ImportRowError(row=row_index, message=f"Teacher email already exists: {email}"))
                continue

        if teacher.name != name:
            teacher.name = name
            changed = True
        normalized_designation = designation or teacher.designation or "Faculty"
        if teacher.designation != normalized_designation:
            teacher.designation = normalized_designation
            changed = True
        if phone is not None and teacher.phone != phone:
            teacher.phone = phone
            changed = True
        if email is not None and teacher.email != email:
            teacher.email = email
            changed = True
        if teacher.department != department:
            teacher.department = department
            changed = True

        supplied_password = _value_or_none(row.get("password"))
        if supplied_password:
            user.password_hash = get_password_hash(supplied_password)
            passwords_reset += 1
            changed = True
        if is_active is not None:
            if user.is_active != is_active:
                user.is_active = is_active
                changed = True

        if changed:
            updated_teachers += 1

    return TeacherImportResult(
        processed_rows=len(rows),
        created_teachers=created_teachers,
        updated_teachers=updated_teachers,
        passwords_reset=passwords_reset,
        errors=errors,
    )
