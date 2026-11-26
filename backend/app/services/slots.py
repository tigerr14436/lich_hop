from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    Appointment,
    AppointmentStatus,
    AvailabilityException,
    MeetingSettings,
    TeacherAvailability,
)
from app.services.slot_engine import Config, Interval, Rule, compute_slots

ACTIVE_STATUSES = (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED)


def school_tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def get_or_create_settings(db: Session, teacher_id: int) -> MeetingSettings:
    s = db.get(MeetingSettings, teacher_id)
    if s is None:
        s = MeetingSettings(teacher_id=teacher_id)
        db.add(s)
        db.flush()
        db.refresh(s)
    return s


def get_slots(
    db: Session,
    teacher_id: int,
    date_from: date,
    date_to: date,
    now: datetime | None = None,
    exclude_appointment_id: int | None = None,
) -> list[Interval]:
    tz = school_tz()
    now = now or datetime.now(UTC)

    rules = [
        Rule(r.weekday, r.start_time, r.end_time, r.valid_from, r.valid_to)
        for r in db.scalars(
            select(TeacherAvailability).where(TeacherAvailability.teacher_id == teacher_id)
        )
    ]
    st = get_or_create_settings(db, teacher_id)
    config = Config(st.slot_minutes, st.buffer_minutes, st.max_advance_days)

    exceptions = set(
        db.scalars(
            select(AvailabilityException.day).where(
                AvailabilityException.teacher_id == teacher_id,
                AvailabilityException.day >= date_from,
                AvailabilityException.day <= date_to,
            )
        )
    )

    range_start = datetime.combine(date_from, time.min, tzinfo=tz)
    range_end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=tz)
    busy_query = select(Appointment).where(
        Appointment.teacher_id == teacher_id,
        Appointment.status.in_(ACTIVE_STATUSES),
        Appointment.start_at < range_end,
        Appointment.end_at > range_start,
    )
    if exclude_appointment_id is not None:
        busy_query = busy_query.where(Appointment.id != exclude_appointment_id)
    busy: list[Interval] = [(a.start_at, a.end_at) for a in db.scalars(busy_query)]
    return compute_slots(rules, config, exceptions, busy, date_from, date_to, now, tz)


def is_bookable(
    db: Session,
    teacher_id: int,
    start: datetime,
    end: datetime,
    now: datetime | None = None,
    exclude_appointment_id: int | None = None,
) -> bool:
    """Kiểm tra (start, end) có đúng là một slot đang trống không."""
    day = start.astimezone(school_tz()).date()
    slots = get_slots(db, teacher_id, day, day, now, exclude_appointment_id)
    return any(s == start and e == end for s, e in slots)


def count_active_appointments_on_day(db: Session, teacher_id: int, day: date) -> int:
    tz = school_tz()
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = start + timedelta(days=1)
    return len(
        db.scalars(
            select(Appointment.id).where(
                Appointment.teacher_id == teacher_id,
                Appointment.status.in_(ACTIVE_STATUSES),
                Appointment.start_at >= start,
                Appointment.start_at < end,
            )
        ).all()
    )
