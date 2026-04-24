from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import ChatRole, UserRole


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    username: str
    password: str


class ActionResult(BaseModel):
    message: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    role: UserRole
    is_active: bool
    created_at: datetime
    is_developer: bool = False


class TeacherCreate(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=8, max_length=128)
    emp_id: str
    name: str
    designation: str
    phone: str | None = None
    email: str | None = None
    department: str = "CSE"


class TeacherUpdate(BaseModel):
    emp_id: str | None = None
    name: str | None = None
    designation: str | None = None
    phone: str | None = None
    email: str | None = None
    department: str | None = None


class TeacherAccessUpdate(BaseModel):
    is_active: bool


class TeacherPasswordReset(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class TeacherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    emp_id: str
    name: str
    designation: str
    phone: str | None = None
    email: str | None = None
    department: str
    user: UserOut


class StudentCreate(BaseModel):
    roll_no: str
    name: str
    year: int
    section: str
    email: str | None = None
    phone: str | None = None
    cgpa: float | None = None
    department: str = "CSE"
    class_id: uuid.UUID | None = None


class StudentUpdate(BaseModel):
    name: str | None = None
    year: int | None = None
    section: str | None = None
    email: str | None = None
    phone: str | None = None
    cgpa: float | None = None
    department: str | None = None


class StudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    roll_no: str
    name: str
    year: int
    section: str
    email: str | None = None
    phone: str | None = None
    cgpa: float | None = None
    department: str
    created_at: datetime
    updated_at: datetime


class ClassCreate(BaseModel):
    academic_year: str
    year_of_study: int = Field(ge=1, le=4)
    section: str
    label: str | None = None


class ClassUpdate(BaseModel):
    academic_year: str | None = None
    year_of_study: int | None = Field(default=None, ge=1, le=4)
    section: str | None = None


class ClassDeleteAllResult(BaseModel):
    deleted_classes: int
    message: str


class ClassOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    academic_year: str
    year_of_study: int
    section: str
    label: str
    created_by_user_id: uuid.UUID
    created_at: datetime
    student_count: int = 0


class ClassStatsOut(BaseModel):
    classes: int
    students: int
    years: int
    sections: int
    academic_years: int


class ClassBulkCreateRequest(BaseModel):
    academic_year: str
    years: list[int] = Field(default_factory=lambda: [1, 2, 3, 4], min_length=1)
    sections: list[str] = Field(default_factory=lambda: ["A", "B", "C", "D"], min_length=1)
    label_prefix: str = "CSE"


class ClassBulkCreateResult(BaseModel):
    created_count: int
    existing_count: int
    created_classes: list[ClassOut]
    existing_classes: list[ClassOut]


class EnrollmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    class_id: uuid.UUID
    start_date: date
    end_date: date | None = None


class ImportRowError(BaseModel):
    row: int
    message: str


class ImportResult(BaseModel):
    class_id: uuid.UUID
    processed_rows: int
    created_students: int
    updated_students: int
    enrollments_created: int
    errors: list[ImportRowError]


class TeacherImportResult(BaseModel):
    processed_rows: int
    created_teachers: int
    updated_teachers: int
    passwords_reset: int
    errors: list[ImportRowError]


class ExportTokenResponse(BaseModel):
    download_url: str
    expires_at: datetime


class ChatSessionCreate(BaseModel):
    title: str | None = None
    class_id: uuid.UUID | None = None


class ChatSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    class_id: uuid.UUID | None = None
    title: str
    created_at: datetime
    updated_at: datetime


class ChatMessageCreate(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    scope_year: int | None = Field(default=None, ge=1, le=4)
    scope_section: str | None = Field(default=None, max_length=10)


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    role: ChatRole
    content: str
    tool_output: dict[str, Any] | None = None
    created_at: datetime


class ChatResponse(BaseModel):
    assistant_message: ChatMessageOut
    tool_output: dict[str, Any]
    memory_summary: str


class MemoryOut(BaseModel):
    summary: str
    updated_at: datetime


class SeedHODRequest(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=8, max_length=128)


class AdminPurgeRequest(BaseModel):
    action: Literal["students", "classes", "teachers", "chat", "audit", "all_non_hod"]
    confirm_text: str = Field(min_length=1, max_length=32)


class AdminPurgeResult(BaseModel):
    action: str
    deleted: dict[str, int]
    message: str


class RuntimeRequestEventOut(BaseModel):
    timestamp: datetime
    method: str
    path: str
    status_code: int
    duration_ms: float
    is_slow: bool
    is_server_error: bool


class DeveloperAuditEventOut(BaseModel):
    created_at: datetime
    action: str
    entity_type: str
    entity_id: str
    actor_user_id: uuid.UUID | None = None
    details: dict[str, Any] | None = None


class DeveloperInsightsOut(BaseModel):
    generated_at: datetime
    runtime_window_hours: int
    slow_requests_window_count: int
    server_errors_window_count: int
    audit_events_24h: int
    import_failures_24h: int
    destructive_actions_24h: int
    recent_slow_requests: list[RuntimeRequestEventOut]
    recent_server_errors: list[RuntimeRequestEventOut]
    recent_risky_audit_events: list[DeveloperAuditEventOut]
