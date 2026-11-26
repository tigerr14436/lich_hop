"""Nội dung email cho từng sự kiện. Các hàm chỉ XẾP HÀNG thông báo (cùng giao dịch với hành động)."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    Appointment,
    AppointmentStatus,
    Meeting,
    MeetingParticipant,
    ResponseStatus,
    Student,
    User,
)
from app.services.formatting import fmt_range
from app.services.notifications import queue
from app.services.slots import school_tz


def _when(start: datetime, end: datetime) -> str:
    return fmt_range(start, end, school_tz())


def _body(name: str, lines: list[str]) -> str:
    base = get_settings().app_base_url
    return "\n".join([
        f"Xin chào {name},", "", *lines, "",
        f"Đăng nhập để xem chi tiết: {base}", "",
        "Trân trọng,", "Hệ thống đặt lịch họp trường học",
    ])


def _send(db: Session, user: User | None, type_: str, subject: str, lines: list[str], **kw):
    if user is not None:
        return queue(db, user, type_, subject, _body(user.full_name, lines), **kw)
    return None


# ======================= LỊCH HẸN 1:1 =======================
def _appt_ctx(db: Session, a: Appointment):
    teacher = db.get(User, a.teacher_id)
    parent = db.get(User, a.parent_id)
    student = db.get(Student, a.student_id) if a.student_id else None
    return teacher, parent, (student.full_name if student else None)


def _appt_lines(a: Appointment, teacher: User, parent: User, student: str | None) -> list[str]:
    lines = [f"Thời gian: {_when(a.start_at, a.end_at)}",
             f"Giáo viên: {teacher.full_name}", f"Phụ huynh: {parent.full_name}"]
    if student:
        lines.append(f"Học sinh: {student}")
    if a.note:
        lines.append(f"Nội dung trao đổi: {a.note}")
    return lines


def appointment_created(db: Session, a: Appointment) -> None:
    teacher, parent, student = _appt_ctx(db, a)
    lines = _appt_lines(a, teacher, parent, student)
    kw = {"appointment_id": a.id}
    if a.status == AppointmentStatus.CONFIRMED:
        _send(db, parent, "appointment_confirmed", "Lịch hẹn của bạn đã được xác nhận", lines, **kw)
        _send(db, teacher, "appointment_created", "Có lịch hẹn mới (đã tự động xác nhận)", lines, **kw)
    else:
        _send(db, parent, "appointment_requested", "Đã gửi yêu cầu đặt lịch hẹn",
              [*lines, "", "Lịch hẹn đang chờ giáo viên xác nhận."], **kw)
        _send(db, teacher, "appointment_created", "Yêu cầu lịch hẹn mới cần xác nhận",
              [*lines, "", "Vui lòng xác nhận hoặc từ chối yêu cầu này."], **kw)


def appointment_confirmed(db: Session, a: Appointment) -> None:
    teacher, parent, student = _appt_ctx(db, a)
    _send(db, parent, "appointment_confirmed", "Lịch hẹn của bạn đã được xác nhận",
          _appt_lines(a, teacher, parent, student), appointment_id=a.id)


def appointment_rejected(db: Session, a: Appointment) -> None:
    teacher, parent, student = _appt_ctx(db, a)
    _send(db, parent, "appointment_rejected", "Lịch hẹn của bạn đã bị từ chối",
          [*_appt_lines(a, teacher, parent, student), "", f"Lý do: {a.reject_reason}",
           "Bạn có thể chọn một khung giờ khác để đặt lại."], appointment_id=a.id)


def appointment_cancelled(db: Session, a: Appointment, actor: User) -> None:
    teacher, parent, student = _appt_ctx(db, a)
    lines = [*_appt_lines(a, teacher, parent, student), "", f"Lịch hẹn đã được huỷ bởi {actor.full_name}."]
    for user in (teacher, parent):
        if user is not None and user.id != actor.id:
            _send(db, user, "appointment_cancelled", "Lịch hẹn đã bị huỷ", lines, appointment_id=a.id)


def appointment_rescheduled(db: Session, a: Appointment, old_start: datetime, old_end: datetime) -> None:
    teacher, parent, student = _appt_ctx(db, a)
    lines = [f"Giờ cũ: {_when(old_start, old_end)}", *_appt_lines(a, teacher, parent, student)]
    kw = {"appointment_id": a.id}
    if a.status == AppointmentStatus.CONFIRMED:
        note_t, note_p = "Lịch hẹn đã được tự động xác nhận.", "Lịch hẹn đã được xác nhận."
    else:
        note_t, note_p = ("Vui lòng xác nhận lại lịch hẹn.",
                          "Lịch hẹn đang chờ giáo viên xác nhận lại.")
    _send(db, teacher, "appointment_rescheduled", "Phụ huynh đã đổi giờ lịch hẹn",
          [*lines, "", note_t], **kw)
    _send(db, parent, "appointment_rescheduled", "Bạn đã đổi giờ lịch hẹn",
          [*lines, "", note_p], **kw)


def appointment_reminder(db: Session, a: Appointment) -> int:
    teacher, parent, student = _appt_ctx(db, a)
    lines = _appt_lines(a, teacher, parent, student)
    ts = int(a.start_at.timestamp())
    sent = 0
    for user, who in ((parent, f"giáo viên {teacher.full_name}"), (teacher, f"phụ huynh {parent.full_name}")):
        n = _send(db, user, "appointment_reminder", f"Nhắc lịch hẹn với {who}", lines,
                  appointment_id=a.id, dedupe_key=f"reminder:appt:{a.id}:{ts}:{user.id}")
        sent += 1 if n else 0
    return sent


# ======================= HỌP NỘI BỘ =======================
def _meeting_lines(m: Meeting, creator_name: str) -> list[str]:
    lines = [f"Tiêu đề: {m.title}", f"Thời gian: {_when(m.start_at, m.end_at)}",
             f"Người tổ chức: {creator_name}"]
    if m.location:
        lines.append(f"Địa điểm: {m.location}")
    if m.online_link:
        lines.append(f"Link họp online: {m.online_link}")
    if m.description:
        lines += ["Nội dung:", m.description]
    return lines


def _participants(db: Session, m: Meeting, *, exclude: set[int] = frozenset(),
                  skip_declined: bool = False) -> list[User]:
    q = (select(User).join(MeetingParticipant, MeetingParticipant.user_id == User.id)
         .where(MeetingParticipant.meeting_id == m.id))
    if skip_declined:
        q = q.where(MeetingParticipant.response != ResponseStatus.DECLINED)
    return [u for u in db.scalars(q) if u.id not in exclude]


def meeting_invited(db: Session, m: Meeting, user_ids: set[int]) -> None:
    creator = db.get(User, m.created_by)
    lines = [*_meeting_lines(m, creator.full_name), "", "Vui lòng xác nhận bạn có tham dự hay không."]
    for user in db.scalars(select(User).where(User.id.in_(user_ids))):
        if user.id != m.created_by:
            _send(db, user, "meeting_invited", f"Lời mời họp: {m.title}", lines, meeting_id=m.id)


def meeting_updated(db: Session, m: Meeting, actor: User, changed: list[str], time_changed: bool) -> None:
    creator = db.get(User, m.created_by)
    lines = [f"Cuộc họp đã được cập nhật ({', '.join(changed)}).", "",
             *_meeting_lines(m, creator.full_name)]
    if time_changed:
        lines += ["", "Giờ họp đã thay đổi, vui lòng xác nhận lại việc tham dự."]
    for user in _participants(db, m, exclude={actor.id}):
        _send(db, user, "meeting_updated", f"Cuộc họp được cập nhật: {m.title}", lines, meeting_id=m.id)


def meeting_cancelled(db: Session, m: Meeting, actor: User) -> None:
    creator = db.get(User, m.created_by)
    lines = [f"Cuộc họp đã bị huỷ bởi {actor.full_name}.", "", *_meeting_lines(m, creator.full_name)]
    for user in _participants(db, m, exclude={actor.id}):
        _send(db, user, "meeting_cancelled", f"Cuộc họp đã bị huỷ: {m.title}", lines, meeting_id=m.id)


def meeting_response(db: Session, m: Meeting, user: User, response: ResponseStatus) -> None:
    if user.id == m.created_by:
        return
    creator = db.get(User, m.created_by)
    verb = "xác nhận tham dự" if response == ResponseStatus.ACCEPTED else "từ chối tham dự"
    _send(db, creator, "meeting_response", f"{user.full_name} đã {verb}: {m.title}",
          [f"{user.full_name} đã {verb} cuộc họp.", "", f"Tiêu đề: {m.title}",
           f"Thời gian: {_when(m.start_at, m.end_at)}"], meeting_id=m.id)


def meeting_reminder(db: Session, m: Meeting) -> int:
    creator = db.get(User, m.created_by)
    lines = _meeting_lines(m, creator.full_name)
    ts = int(m.start_at.timestamp())
    sent = 0
    for user in _participants(db, m, skip_declined=True):
        n = _send(db, user, "meeting_reminder", f"Nhắc họp: {m.title}", lines, meeting_id=m.id,
                  dedupe_key=f"reminder:meeting:{m.id}:{ts}:{user.id}")
        sent += 1 if n else 0
    return sent
