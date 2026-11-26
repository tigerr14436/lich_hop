from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.db.session import get_db
from app.models import (
    AvailabilityException,
    TeacherAvailability,
    User,
    UserRole,
)
from app.schemas.availability import (
    AvailabilityReplace,
    ExceptionIn,
    ExceptionOut,
    RuleOut,
    SettingsOut,
    SettingsUpdate,
    SlotOut,
    SlotsOut,
)
from app.services import slots as slot_service

router = APIRouter(prefix="/teachers", tags=["availability"])
DB = Annotated[Session, Depends(get_db)]
MAX_RANGE_DAYS = 62


def _teacher_or_404(db: Session, teacher_id: int) -> User:
    t = db.get(User, teacher_id)
    if not t or t.role != UserRole.TEACHER:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy giáo viên")
    return t


def _manage(db: Session, teacher_id: int, user: User) -> User:
    """Chỉ chính giáo viên đó hoặc Admin được quản lý giờ rảnh."""
    t = _teacher_or_404(db, teacher_id)
    if user.role != UserRole.ADMIN and user.id != teacher_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bạn không có quyền với giáo viên này")
    return t


# ----- khung giờ rảnh theo tuần -----
@router.get("/{teacher_id}/availability", response_model=list[RuleOut])
def get_availability(teacher_id: int, db: DB, user: CurrentUser):
    _manage(db, teacher_id, user)
    return db.scalars(
        select(TeacherAvailability)
        .where(TeacherAvailability.teacher_id == teacher_id)
        .order_by(TeacherAvailability.weekday, TeacherAvailability.start_time)
    ).all()


@router.put("/{teacher_id}/availability", response_model=list[RuleOut])
def replace_availability(teacher_id: int, data: AvailabilityReplace, db: DB, user: CurrentUser):
    """Thay toàn bộ lịch rảnh hằng tuần. Lịch hẹn đã đặt trước đó không bị ảnh hưởng."""
    _manage(db, teacher_id, user)
    db.execute(delete(TeacherAvailability).where(TeacherAvailability.teacher_id == teacher_id))
    for r in data.rules:
        db.add(TeacherAvailability(teacher_id=teacher_id, **r.model_dump()))
    db.commit()
    return get_availability(teacher_id, db, user)


# ----- ngày nghỉ / bận -----
@router.get("/{teacher_id}/exceptions", response_model=list[ExceptionOut])
def list_exceptions(teacher_id: int, db: DB, user: CurrentUser, from_: Annotated[
        date | None, Query(alias="from")] = None):
    _manage(db, teacher_id, user)
    stmt = select(AvailabilityException).where(AvailabilityException.teacher_id == teacher_id)
    if from_:
        stmt = stmt.where(AvailabilityException.day >= from_)
    return db.scalars(stmt.order_by(AvailabilityException.day)).all()


@router.post("/{teacher_id}/exceptions", response_model=ExceptionOut,
             status_code=status.HTTP_201_CREATED)
def add_exception(teacher_id: int, data: ExceptionIn, db: DB, user: CurrentUser):
    """Chặn cả một ngày. `affected_appointments` cho biết có bao nhiêu lịch hẹn đã đặt trong ngày đó."""
    _manage(db, teacher_id, user)
    obj = AvailabilityException(teacher_id=teacher_id, day=data.day, reason=data.reason)
    db.add(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ngày này đã được đánh dấu nghỉ") from None
    out = ExceptionOut.model_validate(obj)
    out.affected_appointments = slot_service.count_active_appointments_on_day(db, teacher_id, data.day)
    return out


@router.delete("/{teacher_id}/exceptions/{exception_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exception(teacher_id: int, exception_id: int, db: DB, user: CurrentUser):
    _manage(db, teacher_id, user)
    obj = db.get(AvailabilityException, exception_id)
    if not obj or obj.teacher_id != teacher_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy ngày nghỉ")
    db.delete(obj)
    db.commit()


# ----- cấu hình buổi họp -----
@router.get("/{teacher_id}/settings", response_model=SettingsOut)
def get_meeting_settings(teacher_id: int, db: DB, _: CurrentUser):
    """Mọi người dùng đã đăng nhập đều xem được (để biết thời lượng buổi, hạn huỷ...)."""
    _teacher_or_404(db, teacher_id)
    s = slot_service.get_or_create_settings(db, teacher_id)
    db.commit()
    return s


@router.patch("/{teacher_id}/settings", response_model=SettingsOut)
def update_meeting_settings(teacher_id: int, data: SettingsUpdate, db: DB, user: CurrentUser):
    _manage(db, teacher_id, user)
    s = slot_service.get_or_create_settings(db, teacher_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(s, k, v)
    db.commit()
    return s


# ----- giờ trống -----
@router.get("/{teacher_id}/slots", response_model=SlotsOut)
def get_free_slots(
    teacher_id: int,
    db: DB,
    _: CurrentUser,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
):
    """Các slot còn trống của giáo viên trong khoảng ngày [from, to] (mặc định: 14 ngày tới)."""
    _teacher_or_404(db, teacher_id)
    tz = slot_service.school_tz()
    date_from = date_from or datetime.now(tz).date()
    date_to = date_to or date_from + timedelta(days=13)
    if date_to < date_from:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "`to` phải sau hoặc bằng `from`")
    if (date_to - date_from).days > MAX_RANGE_DAYS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"Chỉ được xem tối đa {MAX_RANGE_DAYS} ngày mỗi lần")
    found = slot_service.get_slots(db, teacher_id, date_from, date_to)
    db.commit()  # lưu cấu hình mặc định nếu vừa được tạo
    return SlotsOut(
        teacher_id=teacher_id,
        timezone=str(tz),
        slots=[SlotOut(start=s.astimezone(tz), end=e.astimezone(tz)) for s, e in found],
    )
