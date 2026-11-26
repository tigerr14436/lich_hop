from datetime import date, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TeacherAvailability(Base):
    """Khung giờ rảnh lặp theo tuần. weekday: 0 = Thứ Hai ... 6 = Chủ nhật."""

    __tablename__ = "teacher_availability"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_avail_weekday"),
        CheckConstraint("end_time > start_time", name="ck_avail_time_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    weekday: Mapped[int] = mapped_column(Integer)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)


class AvailabilityException(Base):
    """Ngày nghỉ / bận của giáo viên (chặn toàn bộ ngày đó)."""

    __tablename__ = "availability_exceptions"
    __table_args__ = (UniqueConstraint("teacher_id", "day", name="uq_exception_teacher_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    day: Mapped[date] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(String(255))


class MeetingSettings(Base):
    __tablename__ = "meeting_settings"
    __table_args__ = (
        CheckConstraint("slot_minutes > 0", name="ck_settings_slot"),
        CheckConstraint("buffer_minutes >= 0", name="ck_settings_buffer"),
    )

    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    slot_minutes: Mapped[int] = mapped_column(Integer, default=15, server_default="15")
    buffer_minutes: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    cancel_before_hours: Mapped[int] = mapped_column(Integer, default=24, server_default="24")
    max_advance_days: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    auto_confirm: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
