"""performance indexes for hot query paths

Revision ID: 20260301_0002
Revises: 20260228_0001
Create Date: 2026-03-01
"""

from __future__ import annotations

from alembic import op


# revision identifiers, used by Alembic.
revision = "20260301_0002"
down_revision = "20260228_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_classes_created_by_user_id", "classes", ["created_by_user_id"], unique=False)
    op.create_index("ix_classes_owner_academic_year", "classes", ["created_by_user_id", "academic_year"], unique=False)

    op.create_index("ix_enrollments_class_id", "enrollments", ["class_id"], unique=False)
    op.create_index("ix_enrollments_student_id", "enrollments", ["student_id"], unique=False)
    op.create_index("ix_enrollments_class_end_date", "enrollments", ["class_id", "end_date"], unique=False)
    op.create_index("ix_enrollments_student_end_date", "enrollments", ["student_id", "end_date"], unique=False)

    op.create_index("ix_chat_sessions_user_updated_at", "chat_sessions", ["user_id", "updated_at"], unique=False)
    op.create_index("ix_chat_messages_session_created_at", "chat_messages", ["session_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_chat_messages_session_created_at", table_name="chat_messages")
    op.drop_index("ix_chat_sessions_user_updated_at", table_name="chat_sessions")

    op.drop_index("ix_enrollments_student_end_date", table_name="enrollments")
    op.drop_index("ix_enrollments_class_end_date", table_name="enrollments")
    op.drop_index("ix_enrollments_student_id", table_name="enrollments")
    op.drop_index("ix_enrollments_class_id", table_name="enrollments")

    op.drop_index("ix_classes_owner_academic_year", table_name="classes")
    op.drop_index("ix_classes_created_by_user_id", table_name="classes")
