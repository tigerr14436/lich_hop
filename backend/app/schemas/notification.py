from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import NotificationStatus


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    subject: str
    body: str
    status: NotificationStatus
    appointment_id: int | None
    meeting_id: int | None
    created_at: datetime
    sent_at: datetime | None


class NotificationAdminOut(NotificationOut):
    user_id: int
    attempts: int
    error: str | None


class TestEmailResult(BaseModel):
    sent_to: str
    status: NotificationStatus
    error: str | None
