import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.db.session import SessionLocal
from app.services.notifications import send_pending
from app.services.reminders import queue_reminders

logger = logging.getLogger("app.scheduler")


def _job_send() -> None:
    try:
        send_pending()
    except Exception:
        logger.exception("Job gửi thông báo lỗi")


def _job_reminders() -> None:
    try:
        with SessionLocal() as db:
            count = queue_reminders(db)
            db.commit()
        if count:
            logger.info("Đã xếp %s thông báo nhắc lịch", count)
        send_pending()
    except Exception:
        logger.exception("Job nhắc lịch lỗi")


def start_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(_job_send, "interval", minutes=1, id="send_pending",
                      max_instances=1, coalesce=True)
    scheduler.add_job(_job_reminders, "interval", minutes=10, id="reminders",
                      max_instances=1, coalesce=True)
    scheduler.start()
    return scheduler
