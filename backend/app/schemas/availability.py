from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RuleIn(BaseModel):
    weekday: int = Field(ge=0, le=6, description="0 = Thứ Hai ... 6 = Chủ nhật")
    start_time: time
    end_time: time
    valid_from: date | None = None
    valid_to: date | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.end_time <= self.start_time:
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu")
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("Ngày hết hiệu lực phải sau ngày bắt đầu hiệu lực")
        return self


class RuleOut(RuleIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


def _dates_overlap(a: RuleIn, b: RuleIn) -> bool:
    a_from, a_to = a.valid_from or date.min, a.valid_to or date.max
    b_from, b_to = b.valid_from or date.min, b.valid_to or date.max
    return a_from <= b_to and b_from <= a_to


class AvailabilityReplace(BaseModel):
    rules: list[RuleIn] = Field(max_length=100)

    @model_validator(mode="after")
    def _no_overlap(self):
        rules = self.rules
        for i, a in enumerate(rules):
            for b in rules[i + 1:]:
                if (
                    a.weekday == b.weekday
                    and a.start_time < b.end_time
                    and b.start_time < a.end_time
                    and _dates_overlap(a, b)
                ):
                    raise ValueError("Các khung giờ rảnh trong cùng một thứ không được chồng nhau")
        return self


class ExceptionIn(BaseModel):
    day: date
    reason: str | None = Field(default=None, max_length=255)


class ExceptionOut(ExceptionIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    affected_appointments: int = 0  # chỉ có ý nghĩa khi vừa tạo


class SettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slot_minutes: int
    buffer_minutes: int
    cancel_before_hours: int
    max_advance_days: int
    auto_confirm: bool


class SettingsUpdate(BaseModel):
    slot_minutes: int | None = Field(default=None, ge=5, le=120)
    buffer_minutes: int | None = Field(default=None, ge=0, le=60)
    cancel_before_hours: int | None = Field(default=None, ge=0, le=168)
    max_advance_days: int | None = Field(default=None, ge=1, le=180)
    auto_confirm: bool | None = None


class SlotOut(BaseModel):
    start: datetime
    end: datetime


class SlotsOut(BaseModel):
    teacher_id: int
    timezone: str
    slots: list[SlotOut]
