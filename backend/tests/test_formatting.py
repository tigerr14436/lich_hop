from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.formatting import fmt_range

TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def test_same_day():
    s = datetime(2026, 11, 20, 16, 0, tzinfo=TZ)
    e = datetime(2026, 11, 20, 16, 15, tzinfo=TZ)
    assert fmt_range(s, e, TZ) == "Thứ Sáu, 20/11/2026, 16:00 - 16:15"


def test_converts_utc_to_local():
    s = datetime(2026, 11, 20, 9, 0, tzinfo=ZoneInfo("UTC"))  # 16:00 giờ VN
    e = datetime(2026, 11, 20, 10, 0, tzinfo=ZoneInfo("UTC"))
    assert fmt_range(s, e, TZ) == "Thứ Sáu, 20/11/2026, 16:00 - 17:00"


def test_multi_day():
    s = datetime(2026, 11, 20, 22, 0, tzinfo=TZ)
    e = datetime(2026, 11, 21, 8, 0, tzinfo=TZ)
    assert fmt_range(s, e, TZ) == "Thứ Sáu, 20/11/2026 22:00 - Thứ Bảy, 21/11/2026 08:00"
