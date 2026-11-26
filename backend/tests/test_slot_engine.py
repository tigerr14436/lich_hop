"""Kiểm thử thuật toán giờ trống — không cần database."""
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.services.slot_engine import Config, Rule, compute_slots

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
MON = date(2030, 1, 7)  # Thứ Hai
NOW = datetime(2030, 1, 1, 0, 0, tzinfo=TZ)


def _local(d, h, m=0):
    return datetime.combine(d, time(h, m), tzinfo=TZ)


def _run(rules, config=Config(15, 5, 30), exceptions=None, busy=None, d1=MON, d2=MON, now=NOW):
    return compute_slots(rules, config, exceptions or set(), busy or [], d1, d2, now, TZ)


def test_grid_with_buffer():
    # 16:00-17:00, slot 15', đệm 5' -> 16:00, 16:20, 16:40 (16:40-16:55 vừa đủ)
    out = _run([Rule(0, time(16), time(17))])
    assert [s.astimezone(TZ).strftime("%H:%M") for s, _ in out] == ["16:00", "16:20", "16:40"]
    assert all(e - s == timedelta(minutes=15) for s, e in out)


def test_no_buffer_packs_tightly():
    out = _run([Rule(0, time(16), time(17))], Config(15, 0, 30))
    assert len(out) == 4


def test_wrong_weekday_gives_nothing():
    assert _run([Rule(1, time(16), time(17))]) == []


def test_exception_day_blocks_everything():
    assert _run([Rule(0, time(16), time(17))], exceptions={MON}) == []


def test_validity_range():
    rule = Rule(0, time(16), time(17), valid_from=MON + timedelta(days=1))
    assert _run([rule]) == []
    rule = Rule(0, time(16), time(17), valid_to=MON - timedelta(days=1))
    assert _run([rule]) == []
    rule = Rule(0, time(16), time(17), valid_from=MON, valid_to=MON)
    assert len(_run([rule])) == 3


def test_past_slots_removed():
    now = _local(MON, 16, 10)  # đã qua slot 16:00
    out = _run([Rule(0, time(16), time(17))], now=now)
    assert [s.astimezone(TZ).strftime("%H:%M") for s, _ in out] == ["16:20", "16:40"]


def test_max_advance_days():
    cfg = Config(15, 5, 3)
    assert _run([Rule(0, time(16), time(17))], cfg, now=_local(MON, 0) - timedelta(days=10)) == []
    assert len(_run([Rule(0, time(16), time(17))], cfg, now=_local(MON, 0) - timedelta(days=2))) == 3


def test_busy_slot_removed_including_partial_overlap():
    busy = [(_local(MON, 16, 20).astimezone(UTC), _local(MON, 16, 35).astimezone(UTC))]
    out = _run([Rule(0, time(16), time(17))], busy=busy)
    assert [s.astimezone(TZ).strftime("%H:%M") for s, _ in out] == ["16:00", "16:40"]
    # lịch hẹn chạm mép (kết thúc đúng 16:20) thì không chặn slot 16:20
    busy = [(_local(MON, 16, 5), _local(MON, 16, 20))]
    out = _run([Rule(0, time(16), time(17))], busy=busy)
    assert "16:20" in [s.astimezone(TZ).strftime("%H:%M") for s, _ in out]


def test_multiple_windows_and_range():
    rules = [Rule(0, time(8), time(9)), Rule(0, time(16), time(17))]
    out = _run(rules, Config(30, 0, 30), d1=MON, d2=MON + timedelta(days=7))
    assert len(out) == (2 + 2) * 2  # 2 thứ Hai x (2 slot sáng + 2 slot chiều)
    assert out == sorted(out)


def test_slot_must_fit_window():
    # cửa sổ 16:00-16:10 không đủ chỗ cho slot 15'
    assert _run([Rule(0, time(16), time(16, 10))]) == []
