"""Họp nội bộ giáo viên: tạo họp, mời người tham dự, phản hồi, huỷ."""
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models import (
    Appointment,
    Meeting,
    MeetingParticipant,
    ResponseStatus,
    User,
    UserRole,
)
from app.schemas.meeting import (
    ConflictWarning,
    MeetingCreate,
    MeetingDetail,
    MeetingOut,
    MeetingUpdate,
    ParticipantOut,
)
from app.services import notify_events as events
from app.services.appointments import ACTIVE
from app.services.slots import school_tz

INVITABLE_ROLES = (UserRole.TEACHER, UserRole.ADMIN)


def _now() -> datetime:
    return datetime.now(UTC)


# ---------- quyền & kiểm tra ----------
def get_visible(db: Session, meeting_id: int, user: User) -> Meeting:
    m = db.get(Meeting, meeting_id)
    if m is None:
        raise DomainError(404, "Không tìm thấy cuộc họp")
    if user.role != UserRole.ADMIN and m.created_by != user.id:
        if db.get(MeetingParticipant, (meeting_id, user.id)) is None:
            raise DomainError(404, "Không tìm thấy cuộc họp")
    return m


def _require_manager(m: Meeting, user: User) -> None:
    if user.role != UserRole.ADMIN and m.created_by != user.id:
        raise DomainError(403, "Chỉ người tạo cuộc họp hoặc Admin mới được thực hiện thao tác này")


def _require_open(m: Meeting, now: datetime) -> None:
    if m.cancelled_at is not None:
        raise DomainError(409, "Cuộc họp đã bị huỷ")
    if m.end_at <= now:
        raise DomainError(409, "Cuộc họp đã kết thúc")


def _validate_invitees(db: Session, ids: set[int]) -> None:
    if not ids:
        return
    ok = set(db.scalars(
        select(User.id).where(User.id.in_(ids), User.is_active.is_(True),
                              User.role.in_(INVITABLE_ROLES))
    ))
    bad = sorted(ids - ok)
    if bad:
        raise DomainError(
            422, f"Chỉ mời được giáo viên hoặc Admin đang hoạt động. Không hợp lệ: {bad}"
        )


def find_conflicts(
    db: Session, user_ids: set[int], start: datetime, end: datetime,
    exclude_meeting_id: int | None = None,
) -> list[ConflictWarning]:
    """Cảnh báo (không chặn) ai đó đã có họp khác hoặc lịch hẹn phụ huynh trùng giờ."""
    if not user_ids:
        return []
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(user_ids)))}
    seen: set[tuple[int, str]] = set()

    q = (
        select(MeetingParticipant.user_id, Meeting.title)
        .join(Meeting, Meeting.id == MeetingParticipant.meeting_id)
        .where(
            MeetingParticipant.user_id.in_(user_ids),
            MeetingParticipant.response != ResponseStatus.DECLINED,
            Meeting.cancelled_at.is_(None),
            Meeting.start_at < end,
            Meeting.end_at > start,
        )
    )
    if exclude_meeting_id is not None:
        q = q.where(Meeting.id != exclude_meeting_id)
    for uid, title in db.execute(q):
        seen.add((uid, f'Đã có cuộc họp "{title}" trùng giờ'))

    qa = select(Appointment.teacher_id).where(
        Appointment.teacher_id.in_(user_ids),
        Appointment.status.in_(ACTIVE),
        Appointment.start_at < end,
        Appointment.end_at > start,
    )
    for (uid,) in db.execute(qa):
        seen.add((uid, "Có lịch hẹn với phụ huynh trùng giờ"))

    return [ConflictWarning(user_id=uid, full_name=names.get(uid, ""), reason=reason)
            for uid, reason in sorted(seen)]


# ---------- hiển thị ----------
def _participants(db: Session, meeting_ids: list[int]):
    rows = db.execute(
        select(MeetingParticipant, User.full_name, User.role)
        .join(User, User.id == MeetingParticipant.user_id)
        .where(MeetingParticipant.meeting_id.in_(meeting_ids))
        .order_by(User.full_name)
    ).all()
    by_meeting: dict[int, list[tuple[MeetingParticipant, str, UserRole]]] = {}
    for p, name, role in rows:
        by_meeting.setdefault(p.meeting_id, []).append((p, name, role))
    return by_meeting


def build_outs(db: Session, meetings: list[Meeting], user: User) -> list[MeetingOut]:
    if not meetings:
        return []
    tz = school_tz()
    parts = _participants(db, [m.id for m in meetings])
    creators = {u.id: u.full_name for u in db.scalars(
        select(User).where(User.id.in_({m.created_by for m in meetings})))}
    outs = []
    for m in meetings:
        plist = parts.get(m.id, [])
        mine = next((p.response for p, _, _ in plist if p.user_id == user.id), None)
        count = lambda r: sum(1 for p, _, _ in plist if p.response == r)  # noqa: E731
        outs.append(MeetingOut(
            id=m.id, title=m.title, description=m.description,
            start_at=m.start_at.astimezone(tz), end_at=m.end_at.astimezone(tz),
            online_link=m.online_link, location=m.location, created_by=m.created_by,
            creator_name=creators.get(m.created_by, ""),
            cancelled_at=m.cancelled_at.astimezone(tz) if m.cancelled_at else None,
            my_response=mine, total_invited=len(plist),
            accepted=count(ResponseStatus.ACCEPTED), declined=count(ResponseStatus.DECLINED),
            pending=count(ResponseStatus.INVITED),
        ))
    return outs


def build_detail(db: Session, meeting_id: int, user: User,
                 warnings: list[ConflictWarning] | None = None) -> MeetingDetail:
    db.expire_all()
    m = db.get(Meeting, meeting_id)
    out = build_outs(db, [m], user)[0]
    plist = _participants(db, [m.id]).get(m.id, [])
    tz = school_tz()
    participants = [
        ParticipantOut(user_id=p.user_id, full_name=name, role=role, response=p.response,
                       responded_at=p.responded_at.astimezone(tz) if p.responded_at else None)
        for p, name, role in plist
    ]
    return MeetingDetail(**out.model_dump(), participants=participants, warnings=warnings or [])


# ---------- hành động ----------
def create_meeting(db: Session, creator: User, data: MeetingCreate) -> tuple[Meeting, list[ConflictWarning]]:
    now = _now()
    if data.start_at <= now:
        raise DomainError(422, "Giờ bắt đầu phải ở trong tương lai")
    invitees = set(data.participant_ids) - {creator.id}
    _validate_invitees(db, invitees)

    m = Meeting(title=data.title.strip(), description=data.description, start_at=data.start_at,
                end_at=data.end_at, online_link=data.online_link, location=data.location,
                created_by=creator.id)
    db.add(m)
    db.flush()
    db.add(MeetingParticipant(meeting_id=m.id, user_id=creator.id,
                              response=ResponseStatus.ACCEPTED, responded_at=now))
    for uid in invitees:
        db.add(MeetingParticipant(meeting_id=m.id, user_id=uid, response=ResponseStatus.INVITED))
    db.flush()
    events.meeting_invited(db, m, invitees)
    warnings = find_conflicts(db, invitees | {creator.id}, m.start_at, m.end_at, m.id)
    return m, warnings


def update_meeting(db: Session, m: Meeting, user: User, data: MeetingUpdate) -> list[ConflictWarning]:
    _require_manager(m, user)
    now = _now()
    _require_open(m, now)
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items()
               if not (v is None and k in {"title", "start_at", "end_at"})}

    new_start = changes.get("start_at", m.start_at)
    new_end = changes.get("end_at", m.end_at)
    if new_end <= new_start:
        raise DomainError(422, "Giờ kết thúc phải sau giờ bắt đầu")
    time_changed = new_start != m.start_at or new_end != m.end_at
    if time_changed and new_start <= now:
        raise DomainError(422, "Giờ bắt đầu phải ở trong tương lai")

    changed: list[str] = []
    if time_changed:
        changed.append("thời gian")
    if "online_link" in changes and changes["online_link"] != m.online_link:
        changed.append("link họp online")
    if "location" in changes and changes["location"] != m.location:
        changed.append("địa điểm")
    if "title" in changes and changes["title"].strip() != m.title:
        changed.append("tiêu đề")

    for k, v in changes.items():
        setattr(m, k, v.strip() if isinstance(v, str) and k == "title" else v)

    warnings: list[ConflictWarning] = []
    if time_changed:  # đổi giờ: mọi người (trừ người tạo) phải phản hồi lại
        for p in db.scalars(select(MeetingParticipant).where(
                MeetingParticipant.meeting_id == m.id, MeetingParticipant.user_id != m.created_by)):
            p.response = ResponseStatus.INVITED
            p.responded_at = None
        db.flush()
        ids = set(db.scalars(select(MeetingParticipant.user_id).where(
            MeetingParticipant.meeting_id == m.id)))
        warnings = find_conflicts(db, ids, new_start, new_end, m.id)
    db.flush()
    if changed:
        events.meeting_updated(db, m, user, changed, time_changed)
    return warnings


def cancel_meeting(db: Session, m: Meeting, user: User) -> None:
    _require_manager(m, user)
    if m.cancelled_at is not None:
        raise DomainError(409, "Cuộc họp đã bị huỷ trước đó")
    m.cancelled_at = _now()
    db.flush()
    events.meeting_cancelled(db, m, user)


def add_participants(db: Session, m: Meeting, user: User, user_ids: list[int]) -> list[ConflictWarning]:
    _require_manager(m, user)
    _require_open(m, _now())
    existing = set(db.scalars(select(MeetingParticipant.user_id).where(
        MeetingParticipant.meeting_id == m.id)))
    new = set(user_ids) - existing
    if not new:
        raise DomainError(409, "Tất cả người này đã có trong danh sách mời")
    _validate_invitees(db, new)
    for uid in new:
        db.add(MeetingParticipant(meeting_id=m.id, user_id=uid, response=ResponseStatus.INVITED))
    db.flush()
    events.meeting_invited(db, m, new)
    return find_conflicts(db, new, m.start_at, m.end_at, m.id)


def remove_participant(db: Session, m: Meeting, user: User, user_id: int) -> None:
    _require_manager(m, user)
    if user_id == m.created_by:
        raise DomainError(409, "Không thể xoá người tạo khỏi cuộc họp")
    p = db.get(MeetingParticipant, (m.id, user_id))
    if p is None:
        raise DomainError(404, "Người này không có trong danh sách mời")
    db.delete(p)
    db.flush()


def respond(db: Session, m: Meeting, user: User, response: ResponseStatus) -> None:
    p = db.get(MeetingParticipant, (m.id, user.id))
    if p is None:
        raise DomainError(403, "Bạn không nằm trong danh sách mời của cuộc họp này")
    _require_open(m, _now())
    p.response = response
    p.responded_at = _now()
    db.flush()
    events.meeting_response(db, m, user, response)
