from __future__ import annotations

import re
import uuid
from datetime import date
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import ChatMessage, Class, Enrollment, Student, Teacher, User, UserRole
from app.rbac.class_scope import teacher_visible_class_filter
from app.services.export_service import ensure_user_can_access_class, generate_export_link
from app.services.llm import get_llm_provider
from app.services.llm.memory import get_memory_summary

EXPORT_RE = re.compile(r"^/export\s+([0-9a-fA-F-]{36})$")
UUID_RE = re.compile(r"([0-9a-fA-F-]{36})")
YEAR_PATTERN = re.compile(r"\b(?:year|yr|y)\s*([1-4])\b", re.IGNORECASE)
ORDINAL_YEAR_PATTERN = re.compile(r"\b([1-4])\s*(?:st|nd|rd|th)\s*(?:year|yr)\b", re.IGNORECASE)
SECTION_PATTERN = re.compile(r"\b(?:section|sec)\s*([A-F])\b", re.IGNORECASE)
YEAR_SECTION_SHORT_PATTERN = re.compile(r"\b(?:year|yr|y)\s*[1-4]\s*[-,:]?\s*([A-F])\b", re.IGNORECASE)
CSE_SECTION_PATTERN = re.compile(r"\bcse\s*[- ]?\s*([A-F])\b", re.IGNORECASE)
SINGLE_SECTION_TOKEN_PATTERN = re.compile(r"\b([A-F])\b", re.IGNORECASE)
ACADEMIC_YEAR_PATTERN = re.compile(r"\b(20\d{2})\s*[-/]\s*(20\d{2})\b")
GREETING_PATTERN = re.compile(r"^(hi|hello|hey|hola|good morning|good afternoon|good evening)\b", re.IGNORECASE)
STUDENT_LOOKUP_PATTERN = re.compile(
    r"(?:details?|info(?:rmation)?|profile)\s+(?:about|of)\s+(?:the\s+)?student\s+(.+?)(?:\s+(?:in|from|for)\b|$)",
    re.IGNORECASE,
)
STUDENT_NAMED_PATTERN = re.compile(
    r"(?:student\s+named|named)\s+(.+?)(?:\s+(?:in|from|for)\b|$)",
    re.IGNORECASE,
)
STUDENT_NAME_OF_PATTERN = re.compile(
    r"name\s+of\s+(?:the\s+)?student\s+(.+?)(?:\s+(?:in|from|for)\b|$)",
    re.IGNORECASE,
)
STUDENT_SIMPLE_PATTERN = re.compile(
    r"(?:student)\s+(.+?)(?:\s+(?:in|from|for)\b|$)",
    re.IGNORECASE,
)
TEACHER_LOOKUP_PATTERN = re.compile(
    r"(?:details?|info(?:rmation)?|profile)\s+(?:about|of)\s+(?:the\s+)?teacher\s+(.+?)(?:\s+(?:in|from|for)\b|$)",
    re.IGNORECASE,
)
TEACHER_NAMED_PATTERN = re.compile(
    r"(?:teacher\s+named|faculty\s+named|staff\s+named|named)\s+(.+?)(?:\s+(?:in|from|for)\b|$)",
    re.IGNORECASE,
)
TEACHER_NAME_OF_PATTERN = re.compile(
    r"name\s+of\s+(?:the\s+)?teacher\s+(.+?)(?:\s+(?:in|from|for)\b|$)",
    re.IGNORECASE,
)
TEACHER_SIMPLE_PATTERN = re.compile(
    r"(?:teacher|faculty|staff)\s+(.+?)(?:\s+(?:in|from|for)\b|$)",
    re.IGNORECASE,
)
WHO_IS_PATTERN = re.compile(
    r"\bwho\s+is\s+([a-z][a-z0-9 .'-]{1,80})",
    re.IGNORECASE,
)
ABOUT_PERSON_PATTERN = re.compile(
    r"\b(?:details?|info(?:rmation)?|profile)\s+(?:about|of)\s+([a-z][a-z0-9 .'-]{1,80})",
    re.IGNORECASE,
)
FREEFORM_ABOUT_PATTERN = re.compile(
    r"\b(?:tell|show|give|share|provide|fetch|find|need)\s+(?:me\s+)?"
    r"(?:details?\s+about|info(?:rmation)?\s+about|about|profile\s+of)\s+"
    r"([a-z][a-z0-9 .'-]{1,80})(?:\s+(?:in|from|for)\b|$)",
    re.IGNORECASE,
)
NORMALIZATION_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (r"\bstudnets\b", "students"),
    (r"\bstudnet\b", "student"),
    (r"\bstduents\b", "students"),
    (r"\bstudentss\b", "students"),
    (r"\bstdnts\b", "students"),
    (r"\bdetials\b", "details"),
    (r"\bsecion\b", "section"),
    (r"\bclss\b", "class"),
)


class ChatAgent:
    def __init__(self) -> None:
        self.provider = get_llm_provider()
        self.settings = get_settings()

    @staticmethod
    def _normalize_text(message: str) -> str:
        text = " ".join(message.strip().lower().split())
        for pattern, replacement in NORMALIZATION_REPLACEMENTS:
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
        return text

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        return set(re.findall(r"[a-z0-9]+", text))

    @staticmethod
    def _contains_any_phrase(text: str, phrases: tuple[str, ...]) -> bool:
        return any(phrase in text for phrase in phrases)

    def handle_message(
        self,
        db: Session,
        user: User,
        session_id: uuid.UUID,
        message: str,
        existing_memory_summary: str = "",
        scope_year: int | None = None,
        scope_section: str | None = None,
        request_base_url: str | None = None,
    ) -> tuple[str, dict[str, Any], str]:
        intent = self._detect_intent(message, scope_year=scope_year, scope_section=scope_section)
        tool_output = self._execute_intent(
            db,
            user,
            intent,
            message,
            scope_year=scope_year,
            scope_section=scope_section,
            request_base_url=request_base_url,
        )
        if intent in {
            "count_students",
            "list_classes",
            "export_class",
            "unsupported",
            "greeting",
            "student_lookup",
            "count_teachers",
            "list_teachers",
            "teacher_lookup",
        }:
            history: list[dict[str, Any]] = []
        else:
            history = self._history(db, session_id)
        memory_summary = existing_memory_summary or get_memory_summary(db, session_id)
        assistant_text = self.provider.format_response(message, tool_output, history, memory_summary)
        return assistant_text, tool_output, memory_summary

    def _history(self, db: Session, session_id: uuid.UUID) -> list[dict[str, Any]]:
        msgs = (
            db.execute(
                select(ChatMessage)
                .where(ChatMessage.session_id == session_id)
                .order_by(desc(ChatMessage.created_at))
                .limit(10)
            )
            .scalars()
            .all()
        )
        msgs.reverse()
        return [{"role": msg.role.value, "content": msg.content} for msg in msgs]

    def _detect_intent(
        self,
        message: str,
        scope_year: int | None = None,
        scope_section: str | None = None,
    ) -> str:
        text = self._normalize_text(message)
        scoped_year, scoped_section, _ = self._extract_year_section(text)
        lookup_term = self._extract_student_lookup_term(text)
        teacher_lookup_term = self._extract_teacher_lookup_term(text)
        normalized_scope_section = self._normalize_scope_section(scope_section)
        has_scope_hint = scope_year is not None or normalized_scope_section is not None
        tokens = self._tokenize(text)
        has_student_word = "student" in tokens or "students" in tokens
        has_teacher_word = bool({"teacher", "teachers", "faculty", "staff", "lecturer", "lecturers"} & tokens)
        has_teacher_context = has_teacher_word or "about teacher" in text or "teacher profile" in text
        has_list_verb = bool({"list", "show", "give", "tell", "display", "fetch"} & tokens)
        has_count_signal = bool({"count", "total", "number", "strength"} & tokens) or "how many" in text or "no of" in text
        has_detail_signal = (
            "detail" in text
            or "details" in text
            or "about" in text
            or "info" in text
            or "information" in text
            or "profile" in text
            or "who is " in text
        )
        has_scope_from_message = scoped_year is not None or scoped_section is not None
        effective_scope_hint = has_scope_hint or has_scope_from_message

        if GREETING_PATTERN.search(text):
            return "greeting"
        if text.startswith("/export"):
            return "export_class"
        if EXPORT_RE.match(text):
            return "export_class"
        export_requested = bool({"export", "download", "csv"} & tokens or "sheet" in tokens or "file" in tokens)
        export_context = (
            has_student_word
            or "class" in tokens
            or "classes" in tokens
            or "details" in tokens
            or self._extract_class_uuid(text) is not None
            or scoped_year is not None
        )
        if export_requested and export_context:
            return "export_class"

        teacher_listing_phrases = (
            "teachers list" in text
            or "teacher list" in text
            or "all teachers" in text
            or "list teachers" in text
            or "list faculty" in text
            or "teacher details" in text
            or "details about teachers" in text
        )
        if has_teacher_word and teacher_listing_phrases:
            return "list_teachers"
        if has_teacher_word and has_count_signal:
            return "count_teachers"
        if teacher_lookup_term is not None and has_teacher_context and (
            "detail" in text
            or "about" in text
            or "info" in text
            or "information" in text
            or "profile" in text
            or "named" in text
            or "who is " in text
            or "teacher " in text
            or "faculty " in text
            or "staff " in text
        ):
            return "teacher_lookup"
        if has_teacher_word and has_list_verb:
            return "list_teachers"

        if has_student_word and has_count_signal:
            return "count_students"
        if lookup_term is not None and (
            has_student_word
            or has_scope_hint
            or "detail" in text
            or "about" in text
            or "info" in text
            or "information" in text
            or "profile" in text
            or "named" in text
            or "name of student" in text
            or "roll no" in text
            or "roll number" in text
            or text.startswith("who is ")
        ):
            return "student_lookup"

        student_listing_phrases = (
            "list students" in text
            or "student list" in text
            or "all students" in text
            or "student names" in text
            or "names of students" in text
            or "students in this class" in text
        )
        if has_student_word and (
            has_list_verb
            or "who" in tokens
            or "records" in tokens
            or "details" in tokens
            or "detail" in tokens
            or "name" in tokens
            or "names" in tokens
            or "individual" in tokens
            or student_listing_phrases
        ):
            return "list_students"

        if ("class" in text or "section" in text) and not has_student_word and (
            has_list_verb or "which" in text or "available" in text or "my" in text
        ):
            return "list_classes"
        if "cgpa" in text and ("top" in text or "highest" in text or "best" in text or "topper" in text):
            return "top_cgpa"

        # Semantic fallback: when scope is set (UI picker or explicit year/section),
        # map broader natural language to DB intents instead of unsupported.
        if effective_scope_hint and not has_teacher_word:
            if has_count_signal or self._contains_any_phrase(
                text,
                (
                    "class strength",
                    "strength in this class",
                    "total strength",
                    "students count",
                    "count in this class",
                ),
            ):
                return "count_students"

            if has_detail_signal:
                fallback_lookup = self._extract_bare_person_phrase(text)
                if fallback_lookup is not None:
                    return "student_lookup"

            if has_list_verb or self._contains_any_phrase(
                text,
                (
                    "who all",
                    "who are there",
                    "all names",
                    "name list",
                    "students available",
                    "students in this class",
                    "show students",
                ),
            ):
                return "list_students"

            fallback_lookup = self._extract_bare_person_phrase(text)
            if fallback_lookup is not None:
                return "student_lookup"

        # Natural language follow-up with only scope phrase defaults to count.
        if scoped_year is not None and scoped_section is not None:
            return "count_students"
        return "unsupported"

    def _extract_class_uuid(self, message: str) -> uuid.UUID | None:
        match = UUID_RE.search(message)
        if not match:
            return None
        try:
            return uuid.UUID(match.group(1))
        except ValueError:
            return None

    def _extract_year_section(self, message: str) -> tuple[int | None, str | None, str | None]:
        year_match = YEAR_PATTERN.search(message) or ORDINAL_YEAR_PATTERN.search(message)
        year = int(year_match.group(1)) if year_match else None

        section_match = SECTION_PATTERN.search(message)
        section = section_match.group(1).upper() if section_match else None
        if section is None and year is not None:
            short_section_match = YEAR_SECTION_SHORT_PATTERN.search(message)
            if short_section_match:
                section = short_section_match.group(1).upper()
        if section is None:
            cse_section_match = CSE_SECTION_PATTERN.search(message)
            if cse_section_match:
                section = cse_section_match.group(1).upper()
        if section is None and year is not None:
            token_matches = SINGLE_SECTION_TOKEN_PATTERN.findall(message.upper())
            if token_matches:
                section = token_matches[-1].upper()

        academic_year_match = ACADEMIC_YEAR_PATTERN.search(message)
        academic_year = None
        if academic_year_match:
            academic_year = f"{academic_year_match.group(1)}-{academic_year_match.group(2)}"

        return year, section, academic_year

    @staticmethod
    def _normalize_scope_section(scope_section: str | None) -> str | None:
        if not scope_section:
            return None
        match = re.search(r"[A-Za-z]", scope_section)
        if not match:
            return None
        return match.group(0).upper()

    @staticmethod
    def _is_generic_lookup_term(term: str, domain: str) -> bool:
        tokens = re.findall(r"[a-z0-9]+", term.lower())
        if not tokens:
            return True

        generic_tokens = {
            "name",
            "names",
            "student",
            "students",
            "teacher",
            "teachers",
            "faculty",
            "staff",
            "lecturer",
            "lecturers",
            "details",
            "detail",
            "info",
            "information",
            "profile",
            "list",
            "an",
            "a",
            "any",
            "the",
            "of",
            "about",
            "what",
            "which",
            "how",
            "many",
            "where",
            "when",
            "please",
            "can",
            "could",
            "you",
            "your",
            "data",
        }
        if domain == "student":
            generic_tokens.update({"person", "individual"})
        return all(token in generic_tokens for token in tokens)

    @staticmethod
    def _lookup_tokens(term: str) -> list[str]:
        tokens = re.findall(r"[a-z0-9]+", term.lower())
        stopwords = {
            "the",
            "a",
            "an",
            "about",
            "of",
            "in",
            "for",
            "from",
            "student",
            "students",
            "details",
            "detail",
            "info",
            "information",
            "profile",
            "name",
            "names",
            "please",
            "tell",
            "show",
            "give",
            "can",
            "could",
            "you",
            "me",
        }
        seen: set[str] = set()
        cleaned: list[str] = []
        for token in tokens:
            if token in stopwords:
                continue
            if len(token) < 2:
                continue
            if token in seen:
                continue
            seen.add(token)
            cleaned.append(token)
            if len(cleaned) >= 8:
                break
        return cleaned

    def _extract_bare_person_phrase(self, message: str) -> str | None:
        cleaned = " ".join(message.strip().split()).lower()
        words = re.findall(r"[a-z][a-z0-9'-]*", cleaned)
        if not words:
            return None

        ignore = {
            "tell",
            "show",
            "give",
            "share",
            "provide",
            "fetch",
            "find",
            "need",
            "can",
            "could",
            "would",
            "should",
            "you",
            "your",
            "please",
            "me",
            "about",
            "details",
            "detail",
            "info",
            "information",
            "data",
            "profile",
            "student",
            "students",
            "teacher",
            "teachers",
            "faculty",
            "staff",
            "who",
            "is",
            "are",
            "there",
            "in",
            "from",
            "for",
            "of",
            "the",
            "a",
            "an",
            "this",
            "that",
            "class",
            "section",
            "year",
            "yr",
            "y",
            "count",
            "total",
            "number",
            "strength",
            "list",
            "all",
            "names",
            "name",
            "top",
            "cgpa",
            "average",
            "marks",
            "mark",
            "score",
            "scores",
            "attendance",
            "present",
            "absent",
            "gpa",
            "export",
            "download",
            "csv",
            "sheet",
            "file",
        }
        candidate_words = [word for word in words if word not in ignore]
        if not candidate_words:
            return None
        if len(candidate_words) > 5:
            return None

        phrase = " ".join(candidate_words).strip(" .,:;")
        if len(phrase) < 2:
            return None
        if self._is_generic_lookup_term(phrase, domain="student"):
            return None
        return phrase

    @staticmethod
    def _student_lookup_score(student: Student, query: str, query_tokens: list[str]) -> int:
        fields = [
            (student.name or "").lower(),
            (student.roll_no or "").lower(),
            (student.email or "").lower(),
            (student.phone or "").lower(),
        ]
        score = 0
        for field in fields:
            if not field:
                continue
            if field == query:
                score = max(score, 300)
            elif query and query in field:
                score = max(score, 180 + min(len(query), 40))

        token_hits = 0
        for token in query_tokens:
            hit = False
            for field in fields:
                if not field:
                    continue
                field_tokens = re.findall(r"[a-z0-9]+", field)
                if field.startswith(token):
                    score += 36
                    hit = True
                    break
                if any(part.startswith(token) for part in field_tokens):
                    score += 30
                    hit = True
                    break
                if token in field:
                    score += 16
                    hit = True
                    break
            if hit:
                token_hits += 1

        if query_tokens and token_hits == len(query_tokens):
            score += 45
        return score

    def _extract_student_lookup_term(self, message: str) -> str | None:
        cleaned = " ".join(message.strip().split())
        for pattern in (
            STUDENT_LOOKUP_PATTERN,
            STUDENT_NAMED_PATTERN,
            STUDENT_NAME_OF_PATTERN,
            STUDENT_SIMPLE_PATTERN,
            FREEFORM_ABOUT_PATTERN,
            ABOUT_PERSON_PATTERN,
            WHO_IS_PATTERN,
        ):
            match = pattern.search(cleaned)
            if not match:
                continue
            term = match.group(1).strip(" .,:;")
            term = re.sub(
                r"^(?:the\s+)?(?:student|students)\s+",
                "",
                term,
                flags=re.IGNORECASE,
            ).strip(" .,:;")
            if len(term) >= 2:
                if self._is_generic_lookup_term(term, domain="student"):
                    continue
                return term
        return None

    def _extract_teacher_lookup_term(self, message: str) -> str | None:
        cleaned = " ".join(message.strip().split())
        for pattern in (
            TEACHER_LOOKUP_PATTERN,
            TEACHER_NAMED_PATTERN,
            TEACHER_NAME_OF_PATTERN,
            TEACHER_SIMPLE_PATTERN,
            FREEFORM_ABOUT_PATTERN,
            ABOUT_PERSON_PATTERN,
            WHO_IS_PATTERN,
        ):
            match = pattern.search(cleaned)
            if not match:
                continue
            term = match.group(1).strip(" .,:;")
            term = re.sub(
                r"^(?:the\s+)?(?:teacher|teachers|faculty|staff|lecturer|lecturers)\s+",
                "",
                term,
                flags=re.IGNORECASE,
            ).strip(" .,:;")
            if len(term) >= 2:
                if self._is_generic_lookup_term(term, domain="teacher"):
                    continue
                return term
        return None

    def _scope_classes(self, db: Session, user: User):
        stmt = select(Class)
        if user.role == UserRole.TEACHER:
            stmt = stmt.where(teacher_visible_class_filter(user.id))
        return stmt

    def _teachers_stmt(self):
        stmt = select(Teacher, User).join(User, Teacher.user_id == User.id)
        if self.settings.developer_usernames_set:
            stmt = stmt.where(func.lower(User.username).notin_(self.settings.developer_usernames_set))
        return stmt

    def _resolve_scope(
        self,
        db: Session,
        user: User,
        message: str,
        default_year: int | None = None,
        default_section: str | None = None,
    ) -> tuple[uuid.UUID | None, int | None, str | None, str | None, str | None]:
        class_id = self._extract_class_uuid(message)
        if class_id is not None:
            clazz = db.scalar(self._scope_classes(db, user).where(Class.id == class_id))
            if clazz is None:
                return None, None, None, None, f"No accessible class found for id {class_id}."
            return clazz.id, clazz.year_of_study, clazz.section.upper(), clazz.academic_year, None

        year, section, academic_year = self._extract_year_section(message)
        if year is None:
            year = default_year
        if section is None:
            section = default_section
        section = self._normalize_scope_section(section)

        if year is None and section is None and academic_year is None:
            return None, None, None, None, None
        if year is None and section is not None:
            return None, None, None, academic_year, "Please specify year for that section. Example: Year 3 Section B."
        if year is None:
            return None, None, section, academic_year, None
        if section is None:
            return None, year, None, academic_year, None

        stmt = self._scope_classes(db, user).where(Class.year_of_study == year, func.upper(Class.section) == section.upper())
        if academic_year:
            stmt = stmt.where(Class.academic_year == academic_year)

        matches = db.execute(stmt.order_by(Class.created_at.desc())).scalars().all()
        if not matches:
            suffix = f" in {academic_year}" if academic_year else ""
            return None, year, section, academic_year, f"No class found for Year {year} Section {section}{suffix} in your access scope."

        if len(matches) > 1:
            options = ", ".join(f"{item.id} ({item.academic_year})" for item in matches[:3])
            return (
                None,
                year,
                section,
                academic_year,
                f"Multiple classes match Year {year} Section {section}. Use /export <class_id>. Matches: {options}",
            )

        selected = matches[0]
        return selected.id, selected.year_of_study, selected.section.upper(), selected.academic_year, None

    def _scoped_students_stmt(
        self,
        db: Session,
        user: User,
        class_id: uuid.UUID | None,
        year_of_study: int | None = None,
        section: str | None = None,
        academic_year: str | None = None,
    ):
        stmt = (
            select(Student)
            .join(Enrollment, Enrollment.student_id == Student.id)
            .join(Class, Class.id == Enrollment.class_id)
            .where(or_(Enrollment.end_date.is_(None), Enrollment.end_date >= date.today()))
        )
        if user.role == UserRole.TEACHER:
            stmt = stmt.where(teacher_visible_class_filter(user.id))
        if class_id is not None:
            stmt = stmt.where(Class.id == class_id)
        elif year_of_study is not None:
            stmt = stmt.where(Class.year_of_study == year_of_study)
            if section is not None:
                stmt = stmt.where(func.upper(Class.section) == section.upper())
            if academic_year is not None:
                stmt = stmt.where(Class.academic_year == academic_year)
        return stmt.distinct()

    @staticmethod
    def _scope_payload(class_id: uuid.UUID | None, year: int | None, section: str | None, academic_year: str | None) -> dict[str, Any]:
        return {
            "class_id": str(class_id) if class_id else None,
            "year_of_study": year,
            "section": section,
            "academic_year": academic_year,
        }

    def _execute_intent(
        self,
        db: Session,
        user: User,
        intent: str,
        message: str,
        scope_year: int | None = None,
        scope_section: str | None = None,
        request_base_url: str | None = None,
    ) -> dict[str, Any]:
        base: dict[str, Any] = {
            "intent": intent,
            "source": "database",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": {},
        }
        normalized_message = self._normalize_text(message)

        if intent == "greeting":
            normalized_scope_section = self._normalize_scope_section(scope_section)
            if scope_year is not None and normalized_scope_section is not None:
                scope_label = f"Year {scope_year} Section {normalized_scope_section}"
            elif scope_year is not None:
                scope_label = f"Year {scope_year}"
            elif normalized_scope_section is not None:
                scope_label = f"Section {normalized_scope_section}"
            else:
                scope_label = "All accessible classes"
            teacher_help = ""
            if user.role == UserRole.HOD:
                teacher_help = (
                    "- list teachers\n"
                    "- count teachers\n"
                    "- details about teacher <name>\n"
                )
            base["data"] = {
                "message": (
                    "I answer only from the department database.\n"
                    f"Current scope: {scope_label}.\n"
                    "Try:\n"
                    "- count students\n"
                    "- list student names\n"
                    "- details about student <name>\n"
                    "- top cgpa\n"
                    "- list classes\n"
                    f"{teacher_help}"
                    "- /export <class_id>"
                )
            }
            return base

        if intent == "unsupported":
            base["error"] = (
                "I can answer only department DB queries.\n"
                "Try: list classes, list student names, count students, details about student <name>, top cgpa, "
                "list teachers (HOD), details about teacher <name> (HOD), /export <class_id>."
            )
            return base

        if intent == "list_classes":
            classes_stmt = self._scope_classes(db, user)
            if scope_year is not None:
                classes_stmt = classes_stmt.where(Class.year_of_study == scope_year)
            normalized_scope_section = self._normalize_scope_section(scope_section)
            if normalized_scope_section is not None:
                classes_stmt = classes_stmt.where(func.upper(Class.section) == normalized_scope_section)

            classes = db.execute(classes_stmt.order_by(Class.created_at.desc())).scalars().all()
            base["data"] = {
                "scope": {
                    "year_of_study": scope_year,
                    "section": normalized_scope_section,
                },
                "classes": [
                    {
                        "id": str(clazz.id),
                        "academic_year": clazz.academic_year,
                        "year_of_study": clazz.year_of_study,
                        "section": clazz.section,
                        "label": clazz.label,
                    }
                    for clazz in classes
                ]
            }
            return base

        if intent in {"count_teachers", "list_teachers", "teacher_lookup"} and user.role != UserRole.HOD:
            base["error"] = "Teacher data access is restricted to HOD account."
            return base

        if intent == "count_teachers":
            teacher_count = db.scalar(select(func.count()).select_from(self._teachers_stmt().subquery())) or 0
            base["data"] = {"count": int(teacher_count)}
            return base

        if intent == "list_teachers":
            teacher_rows = db.execute(self._teachers_stmt().order_by(Teacher.name.asc()).limit(300)).all()
            base["data"] = {
                "count": len(teacher_rows),
                "teachers": [
                    {
                        "id": str(teacher.id),
                        "emp_id": teacher.emp_id,
                        "name": teacher.name,
                        "designation": teacher.designation,
                        "phone": teacher.phone,
                        "email": teacher.email,
                        "department": teacher.department,
                        "username": teacher_user.username,
                        "is_active": bool(teacher_user.is_active),
                    }
                    for teacher, teacher_user in teacher_rows
                ],
            }
            return base

        if intent == "teacher_lookup":
            search_term = self._extract_teacher_lookup_term(normalized_message)
            if not search_term:
                base["error"] = "Please provide a teacher name/emp id/username. Example: details about teacher Rajesh Kumar."
                return base

            like_term = f"%{search_term.lower()}%"
            teacher_rows = (
                db.execute(
                    self._teachers_stmt()
                    .where(
                        or_(
                            func.lower(Teacher.name).like(like_term),
                            func.lower(Teacher.emp_id).like(like_term),
                            func.lower(func.coalesce(Teacher.email, "")).like(like_term),
                            func.lower(func.coalesce(Teacher.phone, "")).like(like_term),
                            func.lower(func.coalesce(User.username, "")).like(like_term),
                            func.lower(func.coalesce(Teacher.designation, "")).like(like_term),
                        )
                    )
                    .order_by(Teacher.name.asc())
                    .limit(25)
                )
                .all()
            )
            base["data"] = {
                "query": search_term,
                "match_count": len(teacher_rows),
                "teachers": [
                    {
                        "id": str(teacher.id),
                        "emp_id": teacher.emp_id,
                        "name": teacher.name,
                        "designation": teacher.designation,
                        "phone": teacher.phone,
                        "email": teacher.email,
                        "department": teacher.department,
                        "username": teacher_user.username,
                        "is_active": bool(teacher_user.is_active),
                    }
                    for teacher, teacher_user in teacher_rows
                ],
            }
            return base

        class_id, resolved_year, resolved_section, resolved_academic_year, class_scope_error = self._resolve_scope(
            db,
            user,
            normalized_message,
            default_year=scope_year,
            default_section=scope_section,
        )
        if class_scope_error is not None:
            base["error"] = class_scope_error
            return base
        scope_payload = self._scope_payload(class_id, resolved_year, resolved_section, resolved_academic_year)

        if intent == "count_students":
            count_stmt = select(func.count()).select_from(
                self._scoped_students_stmt(
                    db,
                    user,
                    class_id,
                    year_of_study=resolved_year,
                    section=resolved_section,
                    academic_year=resolved_academic_year,
                ).subquery()
            )
            count = db.scalar(count_stmt) or 0
            base["data"] = {"count": int(count), "scope": scope_payload}
            return base

        if intent == "list_students":
            students = (
                db.execute(
                    self._scoped_students_stmt(
                        db,
                        user,
                        class_id,
                        year_of_study=resolved_year,
                        section=resolved_section,
                        academic_year=resolved_academic_year,
                    )
                    .order_by(Student.roll_no.asc())
                    .limit(200)
                )
                .scalars()
                .all()
            )
            base["data"] = {
                "scope": scope_payload,
                "students": [
                    {
                        "id": str(student.id),
                        "roll_no": student.roll_no,
                        "name": student.name,
                        "year": student.year,
                        "section": student.section,
                        "cgpa": student.cgpa,
                    }
                    for student in students
                ],
            }
            return base

        if intent == "student_lookup":
            search_term = self._extract_student_lookup_term(normalized_message)
            if not search_term and (scope_year is not None or self._normalize_scope_section(scope_section) is not None):
                search_term = self._extract_bare_person_phrase(normalized_message)
            if not search_term:
                base["error"] = (
                    "Please provide a student name or roll number. "
                    "Example: details about student Venkatesh R in year 3 section B."
                )
                return base

            search_text = search_term.lower().strip()
            search_tokens = self._lookup_tokens(search_text)
            if len(search_text) < 2 and not search_tokens:
                base["error"] = "Please provide at least two characters from student name or roll number."
                return base

            filters = []
            if search_text:
                like_term = f"%{search_text}%"
                filters.extend(
                    [
                        func.lower(Student.name).like(like_term),
                        func.lower(Student.roll_no).like(like_term),
                        func.lower(func.coalesce(Student.email, "")).like(like_term),
                        func.lower(func.coalesce(Student.phone, "")).like(like_term),
                    ]
                )
            for token in search_tokens:
                like_token = f"%{token}%"
                filters.extend(
                    [
                        func.lower(Student.name).like(like_token),
                        func.lower(Student.roll_no).like(like_token),
                        func.lower(func.coalesce(Student.email, "")).like(like_token),
                        func.lower(func.coalesce(Student.phone, "")).like(like_token),
                    ]
                )

            students = (
                db.execute(
                    self._scoped_students_stmt(
                        db,
                        user,
                        class_id,
                        year_of_study=resolved_year,
                        section=resolved_section,
                        academic_year=resolved_academic_year,
                    )
                    .where(or_(*filters))
                    .order_by(Student.roll_no.asc())
                    .limit(150)
                )
                .scalars()
                .all()
            )

            ranked_students = sorted(
                students,
                key=lambda student: (
                    -self._student_lookup_score(student, search_text, search_tokens),
                    student.roll_no,
                ),
            )
            top_students = [student for student in ranked_students if self._student_lookup_score(student, search_text, search_tokens) > 0][:12]

            base["data"] = {
                "query": search_term,
                "scope": scope_payload,
                "match_count": len(top_students),
                "students": [
                    {
                        "id": str(student.id),
                        "roll_no": student.roll_no,
                        "name": student.name,
                        "year": student.year,
                        "section": student.section,
                        "email": student.email,
                        "phone": student.phone,
                        "cgpa": student.cgpa,
                    }
                    for student in top_students
                ],
            }
            return base

        if intent == "top_cgpa":
            students = (
                db.execute(
                    self._scoped_students_stmt(
                        db,
                        user,
                        class_id,
                        year_of_study=resolved_year,
                        section=resolved_section,
                        academic_year=resolved_academic_year,
                    )
                    .where(Student.cgpa.is_not(None))
                    .order_by(Student.cgpa.desc(), Student.roll_no.asc())
                    .limit(10)
                )
                .scalars()
                .all()
            )
            base["data"] = {
                "scope": scope_payload,
                "students": [
                    {
                        "id": str(student.id),
                        "roll_no": student.roll_no,
                        "name": student.name,
                        "cgpa": student.cgpa,
                    }
                    for student in students
                ],
            }
            return base

        if intent == "export_class":
            if class_id is None:
                if resolved_year is not None and resolved_section is None:
                    base["error"] = (
                        "For export, choose a section too. Example: Year 3 Section B or /export <class_id>."
                    )
                    return base
                base["error"] = (
                    "Specify a class using /export <class_id> or include year and section, "
                    "for example: export year 3 section B."
                )
                return base

            ensure_user_can_access_class(db, user, class_id)
            download_url, expires_at = generate_export_link(user, class_id, request_base_url=request_base_url)
            base["data"] = {
                "scope": scope_payload,
                "download_url": download_url,
                "expires_at": expires_at.isoformat(),
            }
            return base

        base["error"] = "No handler for intent"
        return base
