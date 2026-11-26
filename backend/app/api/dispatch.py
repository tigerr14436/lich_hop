from fastapi import BackgroundTasks, Request

from app.services.notifications import dispatch_pending


def schedule_dispatch(request: Request, background: BackgroundTasks) -> None:
    """Dependency cho router: sau mỗi thao tác ghi (đã commit), gửi email đang chờ ở chế độ nền."""
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        background.add_task(dispatch_pending)
