# CSE Department AI Chatbot - API Contract

## Auth
- `POST /me/login`
  - Request: `{ "username": "string", "password": "string" }`
  - Response: `{ "access_token": "string", "token_type": "bearer" }`
- `GET /me`
  - Auth: Bearer token
  - Response: current user profile

## Admin
- `POST /admin/seed-hod`
  - Request: `{ "username": "string", "password": "string" }`
  - Behavior: creates first and only HOD; fails if one already exists
- `GET /admin/stats` (HOD only)
- `POST /admin/purge` (HOD only)
  - Request:
    - `action`: one of `students | classes | teachers | chat | audit | all_non_hod`
    - `confirm_text`: must be `DELETE`
  - Behavior: deletes selected data block(s). `all_non_hod` keeps HOD account and removes other data.

## Teachers (HOD only)
- `GET /teachers`
- `POST /teachers`
- `POST /teachers/import` (multipart file upload: CSV/XLSX)
- `PATCH /teachers/{teacher_id}`
- `POST /teachers/{teacher_id}/reset-password`
- `POST /teachers/{teacher_id}/access`

## Students (HOD + TEACHER)
- `GET /students?class_id=<uuid>&limit=<int>`
- `POST /students`
- `PATCH /students/{student_id}`

## Classes (HOD + TEACHER)
- `GET /classes`
- `POST /classes`
- `POST /classes/bulk-generate`
  - Request example:
    - `academic_year`: `2025-2026`
    - `years`: `[1,2,3,4]`
    - `sections`: `["A","B","C","D"]`
    - `label_prefix`: `"CSE"`
  - Creates separate class entries for each Year x Section and skips existing ones
- `GET /classes/{class_id}/students`

## Import / Export
- `POST /import-export/import/students` (multipart)
  - Fields: `academic_year`, `year_of_study`, `section`, `class_label`, `file`
  - Supports common header aliases (example: `Register number`, `First Nme`, `Mail ID`, `Mobile number`)
  - Falls back to tagged `year_of_study` and `section` if missing in sheet
  - Response includes row-level validation errors
- `GET /import-export/export/{class_id}/token`
  - Returns tokenized download URL
- `GET /import-export/download?token=<signed_token>`
  - Returns CSV attachment

## Chat
- `GET /chat/sessions`
- `POST /chat/sessions`
- `GET /chat/sessions/{session_id}/messages`
- `POST /chat/sessions/{session_id}/messages`
  - Deterministic flow:
    1. intent detection
    2. RBAC scope
    3. DB tool output JSON
    4. LLM provider formatting (never raw hallucinated facts)
- `GET /chat/sessions/{session_id}/memory`

## Security Guarantees
- RBAC checks run in dependency layer before data access.
- Teacher cannot access teacher-management endpoints.
- Teacher student/class scope is limited to classes they created.
- Export links are signed and expire.
- Chat responses are grounded on `TOOL_OUTPUT` only.
