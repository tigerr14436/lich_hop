from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_staff
from app.api.dispatch import schedule_dispatch
from app.db.session import get_db
from app.models import Meeting, MeetingParticipant, User, UserRole
from app.schemas.common import Page
from app.schemas.meeting import (
    MeetingCreate,
    MeetingDetail,
    MeetingOut,
    MeetingUpdate,
    ParticipantsAdd,
    RespondIn,
)
from app.services import meetings as svc
from app.services.slots import school_tz

router = APIRouter(prefix="/meetings", tags=["meetings"],
                   dependencies=[Depends(schedule_dispatch)])
DB = Annotated[Session, Depends(get_db)]
Staff = Annotated[User, Depends(require_staff)]


@router.post("", response_model=MeetingDetail, status_code=status.HTTP_201_CREATED)
def create_meeting(data: MeetingCreate, db: DB, user: Staff):
    """Giáo viên/Admin tạo họp nội bộ và mời giáo viên khác. `warnings` báo ai đang trùng lịch."""
    m, warnings = svc.create_meeting(db, user, data)
    db.commit()
    return svc.build_detail(db, m.id, user, warnings)


@router.get("", response_model=Page[MeetingOut])
def list_meetings(
    db: DB,
    user: CurrentUser,
    scope: Literal["upcoming", "past", "all"] = "all",
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    """Cuộc họp tôi tạo hoặc được mời (Admin thấy tất cả)."""
    if user.role == UserRole.PARENT:
        return Page[MeetingOut](items=[], total=0)
    now = datetime.now(UTC)
    tz = school_tz()
    cond = []
    if user.role != UserRole.ADMIN:
        mine = select(MeetingParticipant.meeting_id).where(MeetingParticipant.user_id == user.id)
        cond.append(or_(Meeting.created_by == user.id, Meeting.id.in_(mine)))
    upcoming = (Meeting.end_at > now) & Meeting.cancelled_at.is_(None)
    if scope == "upcoming":
        cond.append(upcoming)
    elif scope == "past":
        cond.append(~upcoming)
    if date_from:
        cond.append(Meeting.start_at >= datetime.combine(date_from, time.min, tzinfo=tz))
    if date_to:
        cond.append(Meeting.start_at < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=tz))

    total = db.scalar(select(func.count()).select_from(Meeting).where(*cond)) or 0
    order = Meeting.start_at.asc() if scope == "upcoming" else Meeting.start_at.desc()
    rows = db.scalars(select(Meeting).where(*cond).order_by(order).offset(skip).limit(limit)).all()
    return Page[MeetingOut](items=svc.build_outs(db, list(rows), user), total=total)


@router.get("/{meeting_id}", response_model=MeetingDetail)
def get_meeting(meeting_id: int, db: DB, user: Staff):
    m = svc.get_visible(db, meeting_id, user)
    return svc.build_detail(db, m.id, user)


@router.patch("/{meeting_id}", response_model=MeetingDetail)
def update_meeting(meeting_id: int, data: MeetingUpdate, db: DB, user: Staff):
    """Đổi giờ thì mọi người được mời (trừ người tạo) phải phản hồi lại."""
    m = svc.get_visible(db, meeting_id, user)
    warnings = svc.update_meeting(db, m, user, data)
    db.commit()
    return svc.build_detail(db, m.id, user, warnings)


@router.post("/{meeting_id}/cancel", response_model=MeetingDetail)
def cancel_meeting(meeting_id: int, db: DB, user: Staff):
    m = svc.get_visible(db, meeting_id, user)
    svc.cancel_meeting(db, m, user)
    db.commit()
    return svc.build_detail(db, m.id, user)


@router.post("/{meeting_id}/participants", response_model=MeetingDetail)
def add_participants(meeting_id: int, data: ParticipantsAdd, db: DB, user: Staff):
    m = svc.get_visible(db, meeting_id, user)
    warnings = svc.add_participants(db, m, user, data.user_ids)
    db.commit()
    return svc.build_detail(db, m.id, user, warnings)


@router.delete("/{meeting_id}/participants/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_participant(meeting_id: int, user_id: int, db: DB, user: Staff):
    m = svc.get_visible(db, meeting_id, user)
    svc.remove_participant(db, m, user, user_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{meeting_id}/respond", response_model=MeetingDetail)
def respond(meeting_id: int, data: RespondIn, db: DB, user: Staff):
    """Người được mời xác nhận tham dự (accepted) hoặc từ chối (declined)."""
    m = svc.get_visible(db, meeting_id, user)
    svc.respond(db, m, user, data.response)
    db.commit()
    return svc.build_detail(db, m.id, user)
