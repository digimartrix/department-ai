from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


def log_action(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: str,
    actor_user_id: uuid.UUID | str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    actor_uuid: uuid.UUID | None
    if actor_user_id is None:
        actor_uuid = None
    elif isinstance(actor_user_id, uuid.UUID):
        actor_uuid = actor_user_id
    else:
        actor_uuid = uuid.UUID(actor_user_id)

    db.add(
        AuditLog(
            actor_user_id=actor_uuid,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
        )
    )
