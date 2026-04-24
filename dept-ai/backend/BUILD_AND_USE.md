# CSE Department AI Chatbot - Build and Use

## 1) Prerequisites
- macOS with Python 3.11+
- Node.js 20+
- npm 10+
- Neon account

## 2) Neon Setup (Mandatory)
1. Create a Neon account: [https://neon.tech](https://neon.tech)
2. Create a new Neon project.
3. In Neon dashboard, open **Connection Details** and copy the pooled connection string.
4. Set backend `.env`:

```env
DATABASE_URL=postgresql+psycopg2://<user>:<pass>@<host>/<db>?sslmode=require
```

Notes:
- Use `sslmode=require`.
- Prefer Neon pooled endpoint.
- Keep backend pool small (`NEON_POOL_SIZE=5`, `NEON_MAX_OVERFLOW=5`) for serverless Postgres efficiency.
- If first request is slow after idle, keepalive can reduce cold starts:
  - `DB_KEEPALIVE_ENABLED=true`
  - `DB_KEEPALIVE_INTERVAL_SECONDS=45`

## 3) Backend Setup
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Update `.env` values (DATABASE_URL, JWT_SECRET_KEY, etc.).

Optional: configure privileged developer login(s) without creating another HOD row:
```env
DEVELOPER_USERNAMES=veda7
```
Any username listed here gets HOD-level access at runtime while DB still enforces single actual HOD record.

Run migrations:
```bash
alembic -c alembic.ini upgrade head
```

Run API:
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Performance tuning (recommended for local + Neon):
- `AUTH_USER_CACHE_TTL_SECONDS=30`
- `CLASSES_LIST_CACHE_TTL_SECONDS=15`
- `ADMIN_STATS_CACHE_TTL_SECONDS=15`
- `CHAT_SESSIONS_CACHE_TTL_SECONDS=10`
- `DB_KEEPALIVE_ENABLED=true`
- `DB_KEEPALIVE_INTERVAL_SECONDS=45`

## 4) Seed the First HOD Account
Use login page `Seed HOD` button or call API directly:

```bash
curl -X POST http://localhost:8000/admin/seed-hod \
  -H 'Content-Type: application/json' \
  -d '{"username":"hod","password":"StrongPass123"}'
```

Constraint:
- Only one HOD is allowed. Subsequent seed attempts return conflict.

### 4.1) Recommended Two-Account Setup (Developer + HOD/Admin)
- Keep exactly one actual HOD account in DB (example: `hod.cse`)
- Keep developer account as teacher user (example: `veda7`) and add it to `DEVELOPER_USERNAMES`
- This gives a separate developer login with elevated access, without violating one-HOD DB rule

## 5) Frontend Setup
```bash
cd ../frontend
npm install
```

Create `.env.local`:
```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

Run frontend:
```bash
npm run dev
```

Open: [http://localhost:3000](http://localhost:3000)

## 6) Import Students (CSV/XLSX)
1. Login as Teacher/HOD
2. Open **Import** page
3. Provide tags:
   - Academic year
   - Year of study
   - Section
   - Class label
4. Upload `.csv` or `.xlsx`

Validation and behavior:
- Required columns: `roll_no`, `name`, `year`, `section`
- Header aliases are supported, including common exports like:
  - `Register number` -> `roll_no`
  - `First Nme` / `First Name` (+ optional `Last Name`) -> `name`
  - `Mail ID` -> `email`
  - `Mobile number` -> `phone`
- If `year` or `section` is missing in sheet rows, import uses the page tags (`year_of_study`, `section`)
- Upsert students by `roll_no`
- Create enrollment rows for selected class
- Returns row-level errors

## 6.1) Import Teachers (HOD only)
Admin page includes **Bulk Upload Teachers**.

Endpoint:
- `POST /teachers/import` (multipart file field: `file`)

Teacher sheet columns:
- You can upload existing staff sheets directly (no manual reformat required).
- Common headers auto-mapped: `First Nme`, `Last Name`, `Salvation/Salutation`, `Mail ID`, `Mobile number`, `Roll number`.
- If columns like `emp_id`, `username`, or `password` are missing:
  - `emp_id` is auto-generated (from email/phone/row fallback)
  - `username` is auto-generated (from email/emp_id)
  - password defaults to `TEACHER_DEFAULT_PASSWORD`

Behavior:
- Creates teacher + user if `emp_id` does not exist
- Updates teacher details if `emp_id` exists
- If `password` provided for existing teacher, password is reset
- Returns row-level validation errors

## 7) Export Students (CSV)
Two options:
1. **Export page**: enter/select class ID -> generate tokenized link.
2. **Chat command**: `/export <class_id>`

Tokenized link returns CSV download if access is valid.

## 7.1) Year-wise Class Structure (1st/2nd/3rd/4th + Sections)
Use **Classes** page -> **Generate Year/Section Structure**:
- Academic year: example `2025-2026`
- Years: `1,2,3,4`
- Sections: `A,B,C,D` (or more)
- Label prefix: example `CSE`

This creates separate class entries for each Year x Section in the `classes` table.
Note:
- Database remains normalized (single `classes` table with year/section columns), which is the correct scalable design.
- The UI now displays classes grouped year-wise for easier management.

## 8) Chat Behavior and Non-Hallucination Policy
Pipeline:
1. User message
2. Deterministic intent detection
3. RBAC access check
4. DB tool call
5. `TOOL_OUTPUT` JSON
6. LLM formats response from tool output only

Supported intents:
- `list classes`
- `list students`
- `count students`
- `top cgpa`
- `/export <class_id>`

Session memory:
- Full message history per chat session.

Persistent memory:
- Running summary stored in `chat_memory` table.

## 9) LLM Providers (Pluggable)
Configured by `LLM_PROVIDER`:
- `mock` (default): deterministic, no external API calls.
- `api_key`: OpenAI-style API call with `OPENAI_API_KEY`.
- `ollama`: stub only for future use.

To use API key provider:
```env
LLM_PROVIDER=api_key
OPENAI_API_KEY=<your_key>
OPENAI_MODEL=gpt-4o-mini
OPENAI_BASE_URL=https://api.openai.com/v1/chat/completions
```

To switch later to Ollama (future):
```env
LLM_PROVIDER=ollama
```
Current implementation is a safe placeholder and does not run/download local models.

## 10) Testing
Run backend tests:
```bash
cd backend
pytest -q
```

Included coverage:
- RBAC restrictions
- Import validation
- Export authorization
- Chat routing
- Memory persistence

## 11) Manual QA Checklist
- Login as HOD and Teacher
- HOD can create/update/reset/manage teacher access
- Teacher cannot access `/teachers`
- Teacher can import students with tags
- Teacher export works only for own classes
- Chat returns DB-grounded responses only
- Chat `/export <class_id>` returns tokenized link
- Sidebar shows sessions and classes
- UI responsive on mobile and desktop

## 12) Production Deployment Notes
Backend:
- Deploy FastAPI on Render/Fly/railway/etc.
- Set Neon `DATABASE_URL` and secret env vars.
- Run Alembic migrations on deploy.
- Restrict CORS to frontend domain.

Frontend:
- Deploy Next.js on Vercel or similar.
- Set `NEXT_PUBLIC_API_BASE_URL` to backend HTTPS URL.

Security:
- Rotate JWT secret.
- Use HTTPS only.
- Keep export token TTL short.
- Monitor `audit_logs`.

## 14) Developer Dashboard
- New page: `/developer` (visible only to usernames listed in `DEVELOPER_USERNAMES`)
- Purpose: quick bug/performance visibility for engineering troubleshooting
- Data shown:
  - slow requests and server errors (runtime window)
  - import failures and destructive operations from `audit_logs`
  - recent risky audit events with details
- APIs:
  - `GET /admin/developer-insights`
  - `POST /admin/developer-insights/clear`

## 13) HOD Data Cleanup (Danger Zone)
HOD now has a protected cleanup panel in **Admin** page.

Actions available:
- Delete all students data
- Delete all classes data
- Delete all teachers data
- Delete all chat data
- Delete all audit logs
- Delete everything except HOD account (`all_non_hod`)

Safety gate:
- Must type `DELETE` in confirmation field
- Only HOD role can perform these actions

API:
- `POST /admin/purge`
