"""Nghiệp vụ đặt lịch hẹn 1:1 phụ huynh - giáo viên."""
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core.config import get_settings
from app.core.errors import DomainError
from app.models import (
    Appointment,
    AppointmentStatus,
    ParentStudent,
    Student,
    User,
    UserRole,
)
from app.schemas.appointment import AppointmentOut
from app.services import notify_events as events
from app.services.slots import get_or_create_settings, is_bookable, school_tz

ACTIVE = (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED)

Teacher = aliased(User)
Parent = aliased(User)


class BookingError(DomainError):
    """Lỗi nghiệp vụ đặt lịch hẹn."""


def _now() -> datetime:
    return datetime.now(UTC)


# ---------- truy vấn & hiển thị ----------
def base_query():
    return (
        select(Appointment, Teacher.full_name, Parent.full_name, Student.full_name)
        .join(Teacher, Teacher.id == Appointment.teacher_id)
        .join(Parent, Parent.id == Appointment.parent_id)
        .outerjoin(Student, Student.id == Appointment.student_id)
    )


def to_out(row) -> AppointmentOut:
    a, teacher_name, parent_name, student_name = row
    tz = school_tz()
    return AppointmentOut(
        id=a.id, teacher_id=a.teacher_id, teacher_name=teacher_name,
        parent_id=a.parent_id, parent_name=parent_name,
        student_id=a.student_id, student_name=student_name,
        start_at=a.start_at.astimezone(tz), end_at=a.end_at.astimezone(tz),
        status=a.status, note=a.note, reject_reason=a.reject_reason,
        created_at=a.created_at.astimezone(tz),
    )


def load_out(db: Session, appointment_id: int) -> AppointmentOut:
    db.expire_all()
    row = db.execute(base_query().where(Appointment.id == appointment_id)).one()
    return to_out(row)


def visible_filter(user: User):
    if user.role == UserRole.ADMIN:
        return None
    if user.role == UserRole.TEACHER:
        return Appointment.teacher_id == user.id
    return Appointment.parent_id == user.id


def get_visible(db: Session, appointment_id: int, user: User) -> Appointment:
    """Người không liên quan nhận 404 (không tiết lộ lịch hẹn có tồn tại)."""
    a = db.get(Appointment, appointment_id)
    if a is None or (
        user.role != UserRole.ADMIN and user.id not in (a.teacher_id, a.parent_id)
    ):
        raise BookingError(404, "Không tìm thấy lịch hẹn")
    return a


def _require_teacher_side(a: Appointment, user: User) -> None:
    if user.role != UserRole.ADMIN and a.teacher_id != user.id:
        raise BookingError(404, "Không tìm thấy lịch hẹn")


def _require_active(a: Appointment) -> None:
    if a.status not in ACTIVE:
        raise BookingError(409, "Lịch hẹn này đã kết thúc hoặc đã bị huỷ")


def _check_change_window(a: Appointment, cancel_before_hours: int, now: datetime) -> None:
    if a.start_at <= now:
        raise BookingError(409, "Lịch hẹn đã qua giờ bắt đầu")
    if a.start_at - now < timedelta(hours=cancel_before_hours):
        raise BookingError(
            409, f"Chỉ được huỷ hoặc đổi lịch trước giờ hẹn ít nhất {cancel_before_hours} giờ"
        )


def _conflict_message(exc: IntegrityError) -> str | None:
    text = str(exc.orig)
    if "ex_appt_parent_no_overlap" in text:
        return "Bạn đã có một lịch hẹn khác trùng giờ này"
    if "ex_appt_teacher_no_overlap" in text:
        return "Khung giờ vừa có người khác đặt, vui lòng chọn giờ khác"
    return None


# ---------- hành động ----------
def create_appointment(
    db: Session, parent: User, teacher_id: int, student_id: int,
    start_at: datetime, note: str | None,
) -> Appointment:
    teacher = db.get(User, teacher_id)
    if not teacher or teacher.role != UserRole.TEACHER or not teacher.is_active:
        raise BookingError(404, "Không tìm thấy giáo viên")
    if db.get(ParentStudent, (parent.id, student_id)) is None:
        raise BookingError(403, "Học sinh này không phải con của bạn")

    settings = get_or_create_settings(db, teacher_id)
    end_at = start_at + timedelta(minutes=settings.slot_minutes)
    now = _now()

    if not is_bookable(db, teacher_id, start_at, end_at, now):
        raise BookingError(409, "Khung giờ này không còn trống hoặc không hợp lệ")

    max_active = get_settings().max_active_appointments_per_teacher
    active = db.scalar(
        select(func.count()).select_from(Appointment).where(
            Appointment.parent_id == parent.id,
            Appointment.teacher_id == teacher_id,
            Appointment.status.in_(ACTIVE),
            Appointment.end_at > now,
        )
    ) or 0
    if active >= max_active:
        raise BookingError(
            409, f"Bạn chỉ được có tối đa {max_active} lịch hẹn đang chờ với cùng một giáo viên"
        )

    appt = Appointment(
        teacher_id=teacher_id, parent_id=parent.id, student_id=student_id,
        start_at=start_at, end_at=end_at, note=note,
        status=AppointmentStatus.CONFIRMED if settings.auto_confirm else AppointmentStatus.PENDING,
    )
    try:
        with db.begin_nested():
            db.add(appt)
            db.flush()
    except IntegrityError as exc:  # hai người đặt cùng lúc: PostgreSQL chặn người đến sau
        msg = _conflict_message(exc)
        if msg:
            raise BookingError(409, msg) from None
        raise
    events.appointment_created(db, appt)
    return appt


def cancel(db: Session, a: Appointment, user: User) -> Appointment:
    _require_active(a)
    if user.role == UserRole.PARENT:
        settings = get_or_create_settings(db, a.teacher_id)
        _check_change_window(a, settings.cancel_before_hours, _now())
    a.status = AppointmentStatus.CANCELLED
    db.flush()
    events.appointment_cancelled(db, a, user)
    return a


def reschedule(db: Session, a: Appointment, user: User, new_start: datetime) -> Appointment:
    if user.id != a.parent_id:
        raise BookingError(403, "Chỉ phụ huynh đã đặt lịch mới được đổi giờ")
    _require_active(a)
    settings = get_or_create_settings(db, a.teacher_id)
    now = _now()
    _check_change_window(a, settings.cancel_before_hours, now)

    if new_start == a.start_at:
        raise BookingError(422, "Giờ mới trùng với giờ hiện tại")
    new_end = new_start + timedelta(minutes=settings.slot_minutes)
    if not is_bookable(db, a.teacher_id, new_start, new_end, now, exclude_appointment_id=a.id):
        raise BookingError(409, "Khung giờ này không còn trống hoặc không hợp lệ")

    old_start, old_end = a.start_at, a.end_at
    try:
        with db.begin_nested():
            a.start_at = new_start
            a.end_at = new_end
            a.status = (AppointmentStatus.CONFIRMED if settings.auto_confirm
                        else AppointmentStatus.PENDING)
            a.reject_reason = None
            db.flush()
    except IntegrityError as exc:
        db.expire(a)
        msg = _conflict_message(exc)
        if msg:
            raise BookingError(409, msg) from None
        raise
    events.appointment_rescheduled(db, a, old_start, old_end)
    return a


def confirm(db: Session, a: Appointment, user: User) -> Appointment:
    _require_teacher_side(a, user)
    if a.status != AppointmentStatus.PENDING:
        raise BookingError(409, "Chỉ xác nhận được lịch đang chờ duyệt")
    if a.start_at <= _now():
        raise BookingError(409, "Lịch hẹn đã qua giờ bắt đầu")
    a.status = AppointmentStatus.CONFIRMED
    db.flush()
    events.appointment_confirmed(db, a)
    return a


def reject(db: Session, a: Appointment, user: User, reason: str) -> Appointment:
    _require_teacher_side(a, user)
    if a.status != AppointmentStatus.PENDING:
        raise BookingError(409, "Chỉ từ chối được lịch đang chờ duyệt")
    a.status = AppointmentStatus.REJECTED
    a.reject_reason = reason.strip()
    db.flush()
    events.appointment_rejected(db, a)
    return a


def complete(db: Session, a: Appointment, user: User) -> Appointment:
    _require_teacher_side(a, user)
    if a.status != AppointmentStatus.CONFIRMED:
        raise BookingError(409, "Chỉ đánh dấu hoàn thành được lịch đã xác nhận")
    if a.start_at > _now():
        raise BookingError(409, "Buổi hẹn chưa diễn ra")
    a.status = AppointmentStatus.COMPLETED
    db.flush()
    return a
