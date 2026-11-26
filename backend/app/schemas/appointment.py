from datetime import datetime

from pydantic import AwareDatetime, BaseModel, Field

from app.models.enums import AppointmentStatus


class AppointmentCreate(BaseModel):
    teacher_id: int
    student_id: int
    start_at: AwareDatetime = Field(description="Giờ bắt đầu của slot, kèm múi giờ (vd 2026-11-20T16:00:00+07:00)")
    note: str | None = Field(default=None, max_length=1000)


class AppointmentReschedule(BaseModel):
    start_at: AwareDatetime


class AppointmentReject(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


class AppointmentOut(BaseModel):
    id: int
    teacher_id: int
    teacher_name: str
    parent_id: int
    parent_name: str
    student_id: int | None
    student_name: str | None
    start_at: datetime
    end_at: datetime
    status: AppointmentStatus
    note: str | None
    reject_reason: str | None
    created_at: datetime
