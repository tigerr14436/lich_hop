from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_admin
from app.db.session import get_db
from app.models import Notification, NotificationStatus, User
from app.schemas.common import Page
from app.schemas.notification import NotificationAdminOut, NotificationOut, TestEmailResult
from app.services import notifications as svc

router = APIRouter(prefix="/notifications", tags=["notifications"])
DB = Annotated[Session, Depends(get_db)]
Admin = Annotated[User, Depends(require_admin)]
StatusFilter = Annotated[NotificationStatus | None, Query(alias="status")]


@router.get("", response_model=Page[NotificationOut])
def my_notifications(db: DB, user: CurrentUser, status_: StatusFilter = None,
                     skip: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100)):
    """Lịch sử thông báo (email) đã gửi cho tôi."""
    cond = [Notification.user_id == user.id]
    if status_:
        cond.append(Notification.status == status_)
    total = db.scalar(select(func.count()).select_from(Notification).where(*cond)) or 0
    items = db.scalars(select(Notification).where(*cond)
                       .order_by(Notification.id.desc()).offset(skip).limit(limit)).all()
    return Page[NotificationOut](items=[NotificationOut.model_validate(n) for n in items], total=total)


@router.get("/admin", response_model=Page[NotificationAdminOut])
def admin_list(db: DB, _: Admin, status_: StatusFilter = None, user_id: int | None = None,
               skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    """Admin xem toàn bộ thông báo (lọc `status=failed` để tìm email gửi lỗi)."""
    cond = []
    if status_:
        cond.append(Notification.status == status_)
    if user_id is not None:
        cond.append(Notification.user_id == user_id)
    total = db.scalar(select(func.count()).select_from(Notification).where(*cond)) or 0
    items = db.scalars(select(Notification).where(*cond)
                       .order_by(Notification.id.desc()).offset(skip).limit(limit)).all()
    return Page[NotificationAdminOut](
        items=[NotificationAdminOut.model_validate(n) for n in items], total=total)


@router.post("/test-email", response_model=TestEmailResult)
def test_email(db: DB, admin: Admin):
    """Gửi thử một email tới chính Admin để kiểm tra cấu hình SMTP/Mailpit."""
    n = svc.queue(db, admin, "test", "Email thử nghiệm",
                  f"Xin chào {admin.full_name},\n\nĐây là email thử nghiệm từ hệ thống đặt lịch họp.\n"
                  "Nếu bạn đọc được thư này, cấu hình gửi email đã hoạt động.")
    n.attempts = svc.MAX_ATTEMPTS - 1  # thất bại thì báo lỗi ngay, không tự thử lại
    svc.deliver(db, n)
    db.commit()
    return TestEmailResult(sent_to=admin.email, status=n.status, error=n.error)


@router.post("/{notification_id}/retry", response_model=NotificationAdminOut)
def retry(notification_id: int, db: DB, _: Admin, background: BackgroundTasks):
    n = db.get(Notification, notification_id)
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thông báo")
    if n.status != NotificationStatus.FAILED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Chỉ gửi lại được thông báo đã thất bại")
    n.status = NotificationStatus.PENDING
    n.attempts = 0
    n.error = None
    db.commit()
    background.add_task(svc.dispatch_pending)
    return n
