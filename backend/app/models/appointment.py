from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Text, func, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enums import AppointmentStatus, enum_values

_ACTIVE = "status IN ('pending', 'confirmed')"
_RANGE = "tstzrange(start_at, end_at, '[)')"


class Appointment(Base):
    """Lịch hẹn 1:1 giữa phụ huynh và giáo viên.

    Hai ràng buộc EXCLUDE do PostgreSQL tự kiểm tra, an toàn cả khi nhiều người đặt cùng lúc:
    - một giáo viên không có hai lịch (pending/confirmed) chồng thời gian
    - một phụ huynh không có hai lịch (pending/confirmed) chồng thời gian
    """

    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint("end_at > start_at", name="ck_appt_time_order"),
        ExcludeConstraint(
            ("teacher_id", "="), (text(_RANGE), "&&"),
            using="gist", where=text(_ACTIVE), name="ex_appt_teacher_no_overlap",
        ),
        ExcludeConstraint(
            ("parent_id", "="), (text(_RANGE), "&&"),
            using="gist", where=text(_ACTIVE), name="ex_appt_parent_no_overlap",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id", ondelete="SET NULL"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(AppointmentStatus, native_enum=False, length=20, values_callable=enum_values,
             name="appointment_status"),
        default=AppointmentStatus.PENDING,
        index=True,
    )
    note: Mapped[str | None] = mapped_column(Text)
    reject_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
