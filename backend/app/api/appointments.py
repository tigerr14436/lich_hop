from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_parent, require_staff
from app.api.dispatch import schedule_dispatch
from app.db.session import get_db
from app.models import Appointment, AppointmentStatus, User
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentOut,
    AppointmentReject,
    AppointmentReschedule,
)
from app.schemas.common import Page
from app.services import appointments as svc

router = APIRouter(prefix="/appointments", tags=["appointments"],
                   dependencies=[Depends(schedule_dispatch)])
DB = Annotated[Session, Depends(get_db)]
Parent = Annotated[User, Depends(require_parent)]
Staff = Annotated[User, Depends(require_staff)]


def _result(db: Session, appt: Appointment) -> AppointmentOut:
    db.commit()
    return svc.load_out(db, appt.id)


@router.post("", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
def create_appointment(data: AppointmentCreate, db: DB, user: Parent):
    """Phụ huynh đặt lịch với giáo viên cho con của mình, vào một slot đang trống."""
    appt = svc.create_appointment(db, user, data.teacher_id, data.student_id,
                                  data.start_at, data.note)
    return _result(db, appt)


@router.get("", response_model=Page[AppointmentOut])
def list_appointments(
    db: DB,
    user: CurrentUser,
    scope: Literal["upcoming", "past", "all"] = "all",
    status_: Annotated[AppointmentStatus | None, Query(alias="status")] = None,
    teacher_id: int | None = Query(default=None, description="Admin lọc theo giáo viên"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    """Lịch hẹn của tôi: phụ huynh thấy lịch mình đặt, giáo viên thấy lịch được đặt, Admin thấy tất cả."""
    now = datetime.now(UTC)
    cond = []
    vis = svc.visible_filter(user)
    if vis is not None:
        cond.append(vis)
    if teacher_id is not None:
        cond.append(Appointment.teacher_id == teacher_id)
    if status_ is not None:
        cond.append(Appointment.status == status_)
    upcoming = (Appointment.end_at > now) & Appointment.status.in_(svc.ACTIVE)
    if scope == "upcoming":
        cond.append(upcoming)
    elif scope == "past":
        cond.append(~upcoming)

    total = db.scalar(select(func.count()).select_from(Appointment).where(*cond)) or 0
    order = Appointment.start_at.asc() if scope == "upcoming" else Appointment.start_at.desc()
    rows = db.execute(
        svc.base_query().where(*cond).order_by(order).offset(skip).limit(limit)
    ).all()
    return Page[AppointmentOut](items=[svc.to_out(r) for r in rows], total=total)


@router.get("/{appointment_id}", response_model=AppointmentOut)
def get_appointment(appointment_id: int, db: DB, user: CurrentUser):
    appt = svc.get_visible(db, appointment_id, user)
    return svc.load_out(db, appt.id)


@router.post("/{appointment_id}/cancel", response_model=AppointmentOut)
def cancel_appointment(appointment_id: int, db: DB, user: CurrentUser):
    """Phụ huynh huỷ trước hạn (mặc định 24 giờ). Giáo viên/Admin huỷ bất cứ lúc nào."""
    appt = svc.cancel(db, svc.get_visible(db, appointment_id, user), user)
    return _result(db, appt)


@router.post("/{appointment_id}/reschedule", response_model=AppointmentOut)
def reschedule_appointment(appointment_id: int, data: AppointmentReschedule, db: DB, user: Parent):
    """Đổi sang slot trống khác. Lịch quay về trạng thái chờ duyệt (trừ khi giáo viên bật tự xác nhận)."""
    appt = svc.reschedule(db, svc.get_visible(db, appointment_id, user), user, data.start_at)
    return _result(db, appt)


@router.post("/{appointment_id}/confirm", response_model=AppointmentOut)
def confirm_appointment(appointment_id: int, db: DB, user: Staff):
    appt = svc.confirm(db, svc.get_visible(db, appointment_id, user), user)
    return _result(db, appt)


@router.post("/{appointment_id}/reject", response_model=AppointmentOut)
def reject_appointment(appointment_id: int, data: AppointmentReject, db: DB, user: Staff):
    appt = svc.reject(db, svc.get_visible(db, appointment_id, user), user, data.reason)
    return _result(db, appt)


@router.post("/{appointment_id}/complete", response_model=AppointmentOut)
def complete_appointment(appointment_id: int, db: DB, user: Staff):
    appt = svc.complete(db, svc.get_visible(db, appointment_id, user), user)
    return _result(db, appt)

