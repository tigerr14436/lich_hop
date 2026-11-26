import re
from datetime import datetime

from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator

from app.models.enums import ResponseStatus, UserRole

_LINK_RE = re.compile(r"^https?://\S+$")


def _check_link(v: str | None) -> str | None:
    if v is None or v.strip() == "":
        return None
    v = v.strip()
    if len(v) > 500 or not _LINK_RE.match(v):
        raise ValueError("Link họp phải bắt đầu bằng http:// hoặc https://")
    return v


class MeetingCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    start_at: AwareDatetime
    end_at: AwareDatetime
    online_link: str | None = None
    location: str | None = Field(default=None, max_length=255)
    participant_ids: list[int] = Field(default_factory=list, max_length=200)

    _link = field_validator("online_link")(_check_link)

    @model_validator(mode="after")
    def _order(self):
        if self.end_at <= self.start_at:
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu")
        return self


class MeetingUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    start_at: AwareDatetime | None = None
    end_at: AwareDatetime | None = None
    online_link: str | None = None
    location: str | None = Field(default=None, max_length=255)

    _link = field_validator("online_link")(_check_link)

    @model_validator(mode="after")
    def _order(self):
        if self.start_at and self.end_at and self.end_at <= self.start_at:
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu")
        return self


class ParticipantsAdd(BaseModel):
    user_ids: list[int] = Field(min_length=1, max_length=200)


class RespondIn(BaseModel):
    response: ResponseStatus

    @field_validator("response")
    @classmethod
    def _not_invited(cls, v: ResponseStatus) -> ResponseStatus:
        if v == ResponseStatus.INVITED:
            raise ValueError("Chỉ được chọn accepted hoặc declined")
        return v


class ParticipantOut(BaseModel):
    user_id: int
    full_name: str
    role: UserRole
    response: ResponseStatus
    responded_at: datetime | None


class ConflictWarning(BaseModel):
    user_id: int
    full_name: str
    reason: str


class MeetingOut(BaseModel):
    id: int
    title: str
    description: str | None
    start_at: datetime
    end_at: datetime
    online_link: str | None
    location: str | None
    created_by: int
    creator_name: str
    cancelled_at: datetime | None
    my_response: ResponseStatus | None
    total_invited: int
    accepted: int
    declined: int
    pending: int


class MeetingDetail(MeetingOut):
    participants: list[ParticipantOut]
    warnings: list[ConflictWarning] = []  # cảnh báo trùng lịch (không chặn)
