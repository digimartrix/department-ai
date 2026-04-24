from __future__ import annotations

import csv
import re
from io import BytesIO, StringIO

from openpyxl import load_workbook


CANONICAL_ALIASES: dict[str, set[str]] = {
    "roll_no": {
        "roll no",
        "roll number",
        "register no",
        "register number",
        "registration no",
        "registration number",
        "reg no",
        "reg number",
    },
    "name": {"name", "student name", "full name"},
    "first_name": {"first name", "first nme", "firstname", "given name"},
    "last_name": {"last name", "lastname", "surname"},
    "year": {"year", "year of study", "study year"},
    "section": {"section", "sec"},
    "email": {"email", "mail", "mail id", "email id"},
    "phone": {"phone", "phone number", "mobile", "mobile number", "contact number"},
    "cgpa": {"cgpa", "gpa"},
    "department": {"department", "dept", "branch"},
    "emp_id": {
        "emp id",
        "employee id",
        "employee number",
        "employee code",
        "staff id",
        "staff code",
        "roll number",
        "roll no",
    },
    "designation": {"designation", "role", "job title", "title", "salvation", "salutation"},
    "username": {"username", "user name", "login", "login id"},
    "password": {"password", "passcode"},
    "is_active": {"is active", "active", "status"},
}


def _normalize_header(value: object) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = text.replace("_", " ")
    text = text.replace("-", " ")
    text = text.replace("/", " ")
    text = text.replace(".", "")
    text = re.sub(r"\s+", " ", text)
    return text


def _canonical_key(value: object) -> str:
    normalized = _normalize_header(value)
    if not normalized:
        return ""

    for canonical, aliases in CANONICAL_ALIASES.items():
        if normalized == canonical or normalized in aliases:
            return canonical

    return normalized.replace(" ", "_")


def _build_name_if_missing(row: dict[str, str]) -> None:
    if row.get("name"):
        return

    first = row.get("first_name", "").strip()
    last = row.get("last_name", "").strip()
    if not first and not last:
        return
    if not last:
        row["name"] = first
        return
    if not first:
        row["name"] = last
        return

    first_norm = first.lower().replace(".", "").strip()
    last_norm = last.lower().replace(".", "").strip()
    if first_norm.endswith(f" {last_norm}") or first_norm == last_norm:
        row["name"] = first
        return
    if len(last_norm) == 1 and first_norm.endswith(last_norm):
        row["name"] = first
        return

    row["name"] = f"{first} {last}".strip()


def _normalize_row(row: dict[str, object]) -> dict[str, str]:
    normalized: dict[str, str] = {}
    for key, value in row.items():
        if key is None:
            continue
        key_text = str(key).strip()
        if not key_text:
            continue
        if key_text == "__row_num__":
            normalized["__row_num__"] = "" if value is None else str(value).strip()
            continue
        normalized[_canonical_key(key_text)] = "" if value is None else str(value).strip()

    _build_name_if_missing(normalized)
    return normalized


def parse_tabular_file(filename: str, file_bytes: bytes) -> list[dict[str, str]]:
    lower_name = filename.lower()
    if lower_name.endswith(".csv"):
        text = file_bytes.decode("utf-8-sig")
        reader = csv.DictReader(StringIO(text))
        parsed_rows: list[dict[str, str]] = []
        for row_number, row in enumerate(reader, start=2):
            if not row:
                continue
            normalized = _normalize_row(row)
            normalized["__row_num__"] = str(row_number)
            if any(value for key, value in normalized.items() if key != "__row_num__"):
                parsed_rows.append(normalized)
        return parsed_rows

    if lower_name.endswith(".xlsx"):
        workbook = load_workbook(filename=BytesIO(file_bytes), read_only=True, data_only=True)
        try:
            sheet = workbook.active
            rows_iter = sheet.iter_rows(values_only=True)

            head_rows: list[tuple[object, ...]] = []
            for _ in range(25):
                try:
                    head_rows.append(next(rows_iter))
                except StopIteration:
                    break

            if not head_rows:
                return []

            header_row_index = 0
            best_score = -1
            for idx, candidate_row in enumerate(head_rows):
                row_values = [_normalize_header(cell) for cell in candidate_row if _normalize_header(cell)]
                if not row_values:
                    continue

                canonical_hits: set[str] = set()
                for value in row_values:
                    key = _canonical_key(value)
                    if key in {"roll_no", "name", "first_name", "last_name", "year", "section", "email", "phone"}:
                        canonical_hits.add(key)

                score = len(canonical_hits)
                if "roll_no" in canonical_hits:
                    score += 2
                if "name" in canonical_hits or "first_name" in canonical_hits:
                    score += 1

                if score > best_score:
                    best_score = score
                    header_row_index = idx

            headers = [_canonical_key(cell) if cell is not None else "" for cell in head_rows[header_row_index]]
            result: list[dict[str, str]] = []

            def append_row(raw_row: tuple[object, ...], source_row_index: int) -> None:
                as_dict = {headers[idx]: raw_row[idx] for idx in range(len(headers)) if headers[idx] and idx < len(raw_row)}
                normalized = _normalize_row(as_dict)
                normalized["__row_num__"] = str(source_row_index)
                if any(value for key, value in normalized.items() if key != "__row_num__"):
                    result.append(normalized)

            for source_row_index, raw_row in enumerate(head_rows[header_row_index + 1 :], start=header_row_index + 2):
                append_row(raw_row, source_row_index)

            next_row_index = len(head_rows) + 1
            for raw_row in rows_iter:
                append_row(raw_row, next_row_index)
                next_row_index += 1

            return result
        finally:
            workbook.close()

    raise ValueError("Unsupported file format. Use CSV or XLSX.")
