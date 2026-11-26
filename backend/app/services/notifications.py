"""Hàng đợi thông báo (outbox): ghi vào DB cùng giao dịch với hành động, rồi gửi sau khi commit."""
import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import Notification, NotificationStatus, User
from app.services.email_sender import send_email

logger = logging.getLogger("app.email")
MAX_ATTEMPTS = 3


def queue(
    db: Session, user: User | None, type_: str, subject: str, body: str, *,
    appointment_id: int | None = None, meeting_id: int | None = None,
    dedupe_key: str | None = None,
) -> Notification | None:
    """Xếp một thông báo vào hàng đợi. Bỏ qua nếu người nhận bị khoá hoặc đã gửi (dedupe_key trùng)."""
    if user is None or not user.is_active:
        return None
    if dedupe_key and db.scalar(
        select(Notification.id).where(Notification.dedupe_key == dedupe_key)
    ):
        return None
    n = Notification(user_id=user.id, type=type_, subject=subject, body=body,
                     appointment_id=appointment_id, meeting_id=meeting_id,
                     dedupe_key=dedupe_key, status=NotificationStatus.PENDING, attempts=0)
    try:
        with db.begin_nested():
            db.add(n)
            db.flush()
    except IntegrityError:  # chạy song song: bản khác đã xếp rồi
        return None
    return n


def deliver(session: Session, n: Notification) -> bool:
    """Gửi một thông báo; cập nhật trạng thái. Thất bại quá MAX_ATTEMPTS lần thì đánh dấu FAILED."""
    user = session.get(User, n.user_id)
    n.attempts = (n.attempts or 0) + 1
    try:
        if user is None or not user.is_active:
            raise RuntimeError("Người nhận không còn hoạt động")
        send_email(user.email, n.subject, n.body)
    except Exception as exc:
        n.error = str(exc)[:500]
        n.status = (NotificationStatus.FAILED if n.attempts >= MAX_ATTEMPTS
                    else NotificationStatus.PENDING)
        logger.warning("Gửi email #%s thất bại (lần %s): %s", n.id, n.attempts, exc)
        return False
    n.status = NotificationStatus.SENT
    n.sent_at = datetime.now(UTC)
    n.error = None
    return True


def send_pending(db: Session | None = None, limit: int = 50) -> dict[str, int]:
    """Gửi các thông báo đang chờ. Mỗi lần xử lý một dòng (SKIP LOCKED) nên chạy song song vẫn an toàn."""
    session = db or SessionLocal()
    stats = {"sent": 0, "failed": 0, "retry": 0}
    done: set[int] = set()
    try:
        for _ in range(limit):
            stmt = (select(Notification)
                    .where(Notification.status == NotificationStatus.PENDING)
                    .order_by(Notification.id).limit(1).with_for_update(skip_locked=True))
            if done:
                stmt = stmt.where(Notification.id.notin_(done))
            n = session.scalars(stmt).first()
            if n is None:
                break
            done.add(n.id)
            if deliver(session, n):
                stats["sent"] += 1
            elif n.status == NotificationStatus.FAILED:
                stats["failed"] += 1
            else:
                stats["retry"] += 1
            session.commit()
    finally:
        if db is None:
            session.close()
    return stats


def dispatch_pending() -> None:
    """Chạy nền sau mỗi thao tác ghi; lỗi không được làm hỏng request."""
    try:
        send_pending()
    except Exception:
        logger.exception("Lỗi khi gửi thông báo nền")
