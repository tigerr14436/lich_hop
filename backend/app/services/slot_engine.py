"""Thuật toán tính giờ trống (hàm thuần, không đụng database nên dễ kiểm thử).

Một ngày của giáo viên được chia thành các slot liên tiếp trong từng khung giờ rảnh:
    slot = slot_minutes, cách nhau buffer_minutes (thời gian đệm).
Một slot được đặt nếu: ngày đó không nghỉ, nằm trong tương lai, không quá max_advance_days,
và không chồng với lịch hẹn đang chiếm giờ (pending/confirmed).
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo


@dataclass(frozen=True)
class Rule:
    weekday: int  # 0 = Thứ Hai ... 6 = Chủ nhật
    start: time
    end: time
    valid_from: date | None = None
    valid_to: date | None = None


@dataclass(frozen=True)
class Config:
    slot_minutes: int = 15
    buffer_minutes: int = 5
    max_advance_days: int = 30


Interval = tuple[datetime, datetime]


def compute_slots(
    rules: list[Rule],
    config: Config,
    exception_days: set[date],
    busy: list[Interval],
    date_from: date,
    date_to: date,
    now: datetime,
    tz: tzinfo,
) -> list[Interval]:
    slot = timedelta(minutes=config.slot_minutes)
    step = slot + timedelta(minutes=config.buffer_minutes)
    latest = now + timedelta(days=config.max_advance_days)

    found: set[Interval] = set()
    day = date_from
    while day <= date_to:
        if day not in exception_days:
            for r in rules:
                if r.weekday != day.weekday():
                    continue
                if r.valid_from and day < r.valid_from:
                    continue
                if r.valid_to and day > r.valid_to:
                    continue
                cur = datetime.combine(day, r.start, tzinfo=tz)
                window_end = datetime.combine(day, r.end, tzinfo=tz)
                while cur + slot <= window_end:
                    start, end = cur, cur + slot
                    if now < start <= latest and not any(
                        start < b_end and end > b_start for b_start, b_end in busy
                    ):
                        found.add((start, end))
                    cur += step
        day += timedelta(days=1)
    return sorted(found)
