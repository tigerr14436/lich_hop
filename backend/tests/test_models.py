"""Kiểm tra cấu trúc model (không cần database)."""
import app.models  # noqa: F401
from app.db.base import Base

EXPECTED = {
    "users", "classes", "students", "parent_student", "teacher_availability",
    "availability_exceptions", "meeting_settings", "appointments", "meetings",
    "meeting_participants", "notifications",
}


def test_all_tables_registered():
    assert EXPECTED <= set(Base.metadata.tables)


def test_appointment_has_exclusion_constraints():
    names = {c.name for c in Base.metadata.tables["appointments"].constraints}
    assert {"ex_appt_teacher_no_overlap", "ex_appt_parent_no_overlap"} <= names
