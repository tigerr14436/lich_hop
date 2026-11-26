"""initial schema

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ExcludeConstraint

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ACTIVE = "status IN ('pending', 'confirmed')"
RANGE = "tstzrange(start_at, end_at, '[)')"
NOW = sa.text("now()")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("phone", sa.String(20)),
        sa.Column("role", sa.Enum("admin", "teacher", "parent", name="user_role",
                                  native_enum=False, length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role", "users", ["role"])

    op.create_table(
        "classes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("school_year", sa.String(9), nullable=False),
        sa.Column("homeroom_teacher_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.UniqueConstraint("name", "school_year", name="uq_class_name_year"),
    )
    op.create_index("ix_classes_homeroom_teacher_id", "classes", ["homeroom_teacher_id"])

    op.create_table(
        "students",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_code", sa.String(30), nullable=False, unique=True),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="SET NULL")),
    )
    op.create_index("ix_students_class_id", "students", ["class_id"])

    op.create_table(
        "parent_student",
        sa.Column("parent_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("student_id", sa.Integer(),
                  sa.ForeignKey("students.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("relationship", sa.String(30)),
    )

    op.create_table(
        "teacher_availability",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("teacher_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("valid_from", sa.Date()),
        sa.Column("valid_to", sa.Date()),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_avail_weekday"),
        sa.CheckConstraint("end_time > start_time", name="ck_avail_time_order"),
    )
    op.create_index("ix_teacher_availability_teacher_id", "teacher_availability", ["teacher_id"])

    op.create_table(
        "availability_exceptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("teacher_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(255)),
        sa.UniqueConstraint("teacher_id", "day", name="uq_exception_teacher_day"),
    )
    op.create_index("ix_availability_exceptions_teacher_id", "availability_exceptions",
                    ["teacher_id"])

    op.create_table(
        "meeting_settings",
        sa.Column("teacher_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("slot_minutes", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("buffer_minutes", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("cancel_before_hours", sa.Integer(), nullable=False, server_default="24"),
        sa.Column("max_advance_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("auto_confirm", sa.Boolean(), nullable=False, server_default="false"),
        sa.CheckConstraint("slot_minutes > 0", name="ck_settings_slot"),
        sa.CheckConstraint("buffer_minutes >= 0", name="ck_settings_buffer"),
    )

    op.create_table(
        "appointments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("teacher_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(),
                  sa.ForeignKey("students.id", ondelete="SET NULL")),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Enum("pending", "confirmed", "rejected", "cancelled", "completed",
                                    name="appointment_status", native_enum=False, length=20),
                  nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("reject_reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint("end_at > start_at", name="ck_appt_time_order"),
        ExcludeConstraint(("teacher_id", "="), (sa.text(RANGE), "&&"),
                          using="gist", where=sa.text(ACTIVE), name="ex_appt_teacher_no_overlap"),
        ExcludeConstraint(("parent_id", "="), (sa.text(RANGE), "&&"),
                          using="gist", where=sa.text(ACTIVE), name="ex_appt_parent_no_overlap"),
    )
    op.create_index("ix_appointments_teacher_id", "appointments", ["teacher_id"])
    op.create_index("ix_appointments_parent_id", "appointments", ["parent_id"])
    op.create_index("ix_appointments_start_at", "appointments", ["start_at"])
    op.create_index("ix_appointments_status", "appointments", ["status"])

    op.create_table(
        "meetings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("online_link", sa.String(500)),
        sa.Column("location", sa.String(255)),
        sa.Column("created_by", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint("end_at > start_at", name="ck_meeting_time_order"),
    )
    op.create_index("ix_meetings_start_at", "meetings", ["start_at"])
    op.create_index("ix_meetings_created_by", "meetings", ["created_by"])

    op.create_table(
        "meeting_participants",
        sa.Column("meeting_id", sa.Integer(),
                  sa.ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("response", sa.Enum("invited", "accepted", "declined",
                                      name="response_status", native_enum=False, length=20),
                  nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True)),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("appointment_id", sa.Integer(),
                  sa.ForeignKey("appointments.id", ondelete="SET NULL")),
        sa.Column("meeting_id", sa.Integer(),
                  sa.ForeignKey("meetings.id", ondelete="SET NULL")),
        sa.Column("status", sa.Enum("pending", "sent", "failed", name="notification_status",
                                    native_enum=False, length=20), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_status", "notifications", ["status"])


def downgrade() -> None:
    for t in ["notifications", "meeting_participants", "meetings", "appointments",
              "meeting_settings", "availability_exceptions", "teacher_availability",
              "parent_student", "students", "classes", "users"]:
        op.drop_table(t)
