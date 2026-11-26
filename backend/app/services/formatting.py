from datetime import datetime, tzinfo

WEEKDAYS = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật"]


def fmt_range(start: datetime, end: datetime, tz: tzinfo) -> str:
    """vd: 'Thứ Sáu, 20/11/2026, 16:00 - 16:15' (giờ theo múi giờ của trường)."""
    s, e = start.astimezone(tz), end.astimezone(tz)
    day = f"{WEEKDAYS[s.weekday()]}, {s:%d/%m/%Y}"
    if s.date() == e.date():
        return f"{day}, {s:%H:%M} - {e:%H:%M}"
    return f"{day} {s:%H:%M} - {WEEKDAYS[e.weekday()]}, {e:%d/%m/%Y} {e:%H:%M}"
