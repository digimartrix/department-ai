from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User, UserRole
from app.rbac.permissions import require_roles
from app.schemas import ExportTokenResponse, ImportResult
from app.services.export_service import (
    create_class_export_csv,
    decode_export_token,
    ensure_user_can_access_class,
    generate_export_link,
)
from app.services.import_service import ImportTags, import_students
from app.services.query_cache import invalidate_admin_stats_cache, invalidate_classes_cache
from app.utils.audit import log_action

router = APIRouter(prefix="/import-export", tags=["import-export"])


@router.post("/import/students", response_model=ImportResult)
async def import_students_file(
    academic_year: str = Form(...),
    year_of_study: int = Form(...),
    section: str = Form(...),
    class_label: str = Form(...),
    class_id: uuid.UUID | None = Form(default=None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ImportResult:
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing file name")

    content = await file.read()
    result = import_students(
        db=db,
        actor=current_user,
        filename=file.filename,
        file_bytes=content,
        tags=ImportTags(
            academic_year=academic_year,
            year_of_study=year_of_study,
            section=section,
            class_label=class_label,
        ),
        class_id=class_id,
    )

    log_action(
        db,
        action="students.import",
        entity_type="class",
        entity_id=str(result.class_id),
        actor_user_id=str(current_user.id),
        details={
            "processed_rows": result.processed_rows,
            "errors": len(result.errors),
            "filename": file.filename,
        },
    )
    db.commit()
    invalidate_classes_cache()
    invalidate_admin_stats_cache()
    return result


@router.get("/export/{class_id}/token", response_model=ExportTokenResponse)
def get_export_token(
    class_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.HOD, UserRole.TEACHER)),
) -> ExportTokenResponse:
    ensure_user_can_access_class(db, current_user, class_id)
    download_url, expires_at = generate_export_link(current_user, class_id, request_base_url=str(request.base_url))

    log_action(
        db,
        action="students.export_token",
        entity_type="class",
        entity_id=str(class_id),
        actor_user_id=str(current_user.id),
        details={"expires_at": expires_at.isoformat()},
    )
    db.commit()

    return ExportTokenResponse(download_url=download_url, expires_at=expires_at)


@router.get("/download")
def download_export(token: str, db: Session = Depends(get_db)) -> Response:
    payload = decode_export_token(token)

    user_id = payload.get("sub")
    class_id = payload.get("class_id")
    if not user_id or not class_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed export token")

    try:
        user_uuid = uuid.UUID(str(user_id))
        class_uuid = uuid.UUID(str(class_id))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed export token") from exc

    user = db.scalar(select(User).where(User.id == user_uuid))
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid export user")

    clazz = ensure_user_can_access_class(db, user, class_uuid)
    csv_data = create_class_export_csv(db, clazz.id)

    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=class_{clazz.id}.csv"},
    )
