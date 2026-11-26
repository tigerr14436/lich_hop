from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Appointment, AppointmentStatus, Meeting
from app.services import notify_events as events


def queue_reminders(db: Session, now: datetime | None = None) -> int:
    """Xếp thông báo nhắc cho lịch hẹn/cuộc họp sắp diễn ra trong `reminder_hours_before` giờ tới.

    - Chỉ nhắc lịch đã xác nhận / họp chưa huỷ; người đã từ chối họp không được nhắc.
    - Bỏ qua mục vừa tạo hoặc vừa đổi trong cửa sổ nhắc (người dùng vừa nhận email rồi).
    - `dedupe_key` có kèm giờ bắt đầu nên mỗi lần đổi giờ sẽ được nhắc lại, không bao giờ nhắc trùng.
    """
    now = now or datetime.now(UTC)
    window = timedelta(hours=get_settings().reminder_hours_before)
    total = 0

    appointments = db.scalars(select(Appointment).where(
        Appointment.status == AppointmentStatus.CONFIRMED,
        Appointment.start_at > now,
        Appointment.start_at <= now + window,
        Appointment.updated_at <= Appointment.start_at - window,
    )).all()
    for a in appointments:
        total += events.appointment_reminder(db, a)

    meetings = db.scalars(select(Meeting).where(
        Meeting.cancelled_at.is_(None),
        Meeting.start_at > now,
        Meeting.start_at <= now + window,
        Meeting.created_at <= Meeting.start_at - window,
    )).all()
    for m in meetings:
        total += events.meeting_reminder(db, m)

    db.flush()
    return total
