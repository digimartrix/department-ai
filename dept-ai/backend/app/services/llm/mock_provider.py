from __future__ import annotations

import re
from typing import Any

from app.services.llm.base import LLMProvider


class MockLLMProvider(LLMProvider):
    @staticmethod
    def _format_cgpa(value: Any) -> str:
        if value is None:
            return "NA"
        try:
            return f"{float(value):.2f}"
        except (TypeError, ValueError):
            return str(value)

    @staticmethod
    def _scope_label(scope: dict[str, Any] | None) -> str:
        if not scope:
            return "all accessible classes"
        year = scope.get("year_of_study")
        section = scope.get("section")
        academic_year = scope.get("academic_year")
        parts: list[str] = []
        if year:
            parts.append(f"Year {year}")
        if section:
            parts.append(f"Section {section}")
        if academic_year:
            parts.append(f"({academic_year})")
        return " ".join(parts) if parts else "all accessible classes"

    @staticmethod
    def _wants_names_only(user_message: str) -> bool:
        text = user_message.lower()
        return bool(
            re.search(r"\b(name|names|individual|any student|some students)\b", text)
            and not re.search(r"\b(detail|profile|info|information|cgpa|phone|email|roll)\b", text)
        )

    def format_response(
        self,
        user_message: str,
        tool_output: dict[str, Any],
        chat_history: list[dict[str, Any]],
        memory_summary: str,
    ) -> str:
        intent = tool_output.get("intent", "unknown")
        if tool_output.get("error"):
            return f"I could not complete that request: {tool_output['error']}"

        data = tool_output.get("data", {})
        if intent == "count_students":
            scope = data.get("scope")
            return f"Total students in {self._scope_label(scope)}: {data.get('count', 0)}."
        if intent == "count_teachers":
            return f"Total teachers: {data.get('count', 0)}."
        if intent == "list_classes":
            classes = data.get("classes", [])
            if not classes:
                return "No classes found in your access scope."
            lines: list[str] = []
            for clazz in classes:
                lines.append(
                    (
                        f"- Year {clazz['year_of_study']} Section {clazz['section']} "
                        f"({clazz['academic_year']})"
                    )
                )
                lines.append(f"  class_id: {clazz['id']}")
            return "Accessible classes:\n" + "\n".join(lines)
        if intent == "list_teachers":
            teachers = data.get("teachers", [])
            if not teachers:
                return "No teachers found."
            lines = [
                (
                    f"- {teacher['name']} ({teacher['emp_id']}) | {teacher.get('designation') or 'NA'} | "
                    f"username: {teacher.get('username') or 'NA'} | "
                    f"email: {teacher.get('email') or 'NA'} | phone: {teacher.get('phone') or 'NA'} | "
                    f"status: {'ACTIVE' if teacher.get('is_active') else 'DISABLED'}"
                )
                for teacher in teachers[:80]
            ]
            if len(teachers) > 80:
                lines.append(f"- ...and {len(teachers) - 80} more")
            return f"Teachers ({data.get('count', len(teachers))}):\n" + "\n".join(lines)
        if intent == "teacher_lookup":
            teachers = data.get("teachers", [])
            query = data.get("query", "")
            if not teachers:
                return f"No teacher match found for '{query}'."
            lines = [
                (
                    f"- {teacher['name']} ({teacher['emp_id']}) | {teacher.get('designation') or 'NA'} | "
                    f"username: {teacher.get('username') or 'NA'} | "
                    f"email: {teacher.get('email') or 'NA'} | phone: {teacher.get('phone') or 'NA'} | "
                    f"status: {'ACTIVE' if teacher.get('is_active') else 'DISABLED'}"
                )
                for teacher in teachers[:20]
            ]
            return "Matched teachers:\n" + "\n".join(lines)
        if intent == "list_students":
            students = data.get("students", [])
            if not students:
                return "No students found for the current filters and access scope."
            scope_label = self._scope_label(data.get("scope"))
            if self._wants_names_only(user_message):
                lines = [f"- {s['name']} ({s['roll_no']})" for s in students[:15]]
                if len(students) > 15:
                    lines.append(f"- ...and {len(students) - 15} more")
                return f"Student names in {scope_label}:\n" + "\n".join(lines)

            lines = [f"- {s['roll_no']} | {s['name']} | CGPA {self._format_cgpa(s.get('cgpa'))}" for s in students[:60]]
            if len(students) > 60:
                lines.append(f"- ...and {len(students) - 60} more")
            return f"Students in {scope_label}:\n" + "\n".join(lines)
        if intent == "student_lookup":
            students = data.get("students", [])
            query = data.get("query", "")
            if not students:
                return f"No student match found for '{query}' in {self._scope_label(data.get('scope'))}."
            lines = [
                (
                    f"- {s['roll_no']} | {s['name']} | Year {s['year']} Section {s['section']} | "
                    f"Email {s.get('email') or 'NA'} | Phone {s.get('phone') or 'NA'} | CGPA {self._format_cgpa(s.get('cgpa'))}"
                )
                for s in students[:12]
            ]
            return "Matched students:\n" + "\n".join(lines)
        if intent == "top_cgpa":
            top_students = data.get("students", [])
            if not top_students:
                return "No CGPA data available in your scope."
            lines = [
                f"- {s['roll_no']} | {s['name']} | CGPA {self._format_cgpa(s.get('cgpa'))}"
                for s in top_students
            ]
            return "Top students by CGPA:\n" + "\n".join(lines)
        if intent == "export_class":
            link = data.get("download_url")
            expires_at = data.get("expires_at")
            return f"Export link generated:\n{link}\nExpires at: {expires_at}"
        if intent == "greeting":
            return str(data.get("message") or "Try: list classes, count students, list students, top cgpa, /export <class_id>.")

        return "I can help with student counts, class listings, student lists, top CGPA, and export commands."
