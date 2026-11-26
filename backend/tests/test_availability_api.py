from datetime import UTC, datetime, timedelta

from app.models import Appointment, UserRole
from app.services.slots import school_tz
from tests.conftest import login, make_user, needs_db

pytestmark = needs_db

ALL_DAYS = [{"weekday": d, "start_time": "08:00", "end_time": "09:00"} for d in range(7)]


def _setup(client, db, *, buffer=0):
    t = make_user(db, "gv_av@test.vn", UserRole.TEACHER)
    h = login(client, "gv_av@test.vn")
    assert client.put(f"/api/teachers/{t.id}/availability", headers=h,
                      json={"rules": ALL_DAYS}).status_code == 200
    assert client.patch(f"/api/teachers/{t.id}/settings", headers=h,
                        json={"slot_minutes": 15, "buffer_minutes": buffer}).status_code == 200
    return t, h


def _slots(client, h, tid, d1, d2):
    r = client.get(f"/api/teachers/{tid}/slots", headers=h, params={"from": d1, "to": d2})
    assert r.status_code == 200, r.text
    return r.json()["slots"]


def _days():
    today = datetime.now(school_tz()).date()
    return today + timedelta(days=2), today + timedelta(days=3)


def test_replace_and_read_availability(client, db):
    t, h = _setup(client, db)
    rules = client.get(f"/api/teachers/{t.id}/availability", headers=h).json()
    assert len(rules) == 7 and rules[0]["start_time"].startswith("08:00")


def test_overlapping_rules_rejected(client, db):
    t, h = _setup(client, db)
    bad = {"rules": [{"weekday": 0, "start_time": "08:00", "end_time": "10:00"},
                     {"weekday": 0, "start_time": "09:00", "end_time": "11:00"}]}
    assert client.put(f"/api/teachers/{t.id}/availability", headers=h, json=bad).status_code == 422
    bad2 = {"rules": [{"weekday": 0, "start_time": "10:00", "end_time": "09:00"}]}
    assert client.put(f"/api/teachers/{t.id}/availability", headers=h, json=bad2).status_code == 422


def test_other_teacher_forbidden_admin_allowed(client, db):
    t, _ = _setup(client, db)
    make_user(db, "gv_other@test.vn", UserRole.TEACHER)
    make_user(db, "adm_av@test.vn", UserRole.ADMIN)
    h_other = login(client, "gv_other@test.vn")
    h_admin = login(client, "adm_av@test.vn")
    url = f"/api/teachers/{t.id}/availability"
    assert client.put(url, headers=h_other, json={"rules": []}).status_code == 403
    assert client.put(url, headers=h_admin, json={"rules": ALL_DAYS}).status_code == 200


def test_slots_for_parent_and_counts(client, db):
    t, _ = _setup(client, db)
    make_user(db, "ph_av@test.vn", UserRole.PARENT)
    hp = login(client, "ph_av@test.vn")
    d1, d2 = _days()
    slots = _slots(client, hp, t.id, d1, d2)
    assert len(slots) == 8  # 2 ngày x 4 slot (08:00-09:00, 15', không đệm)
    assert slots[0]["start"].endswith("+07:00")


def test_exception_blocks_day(client, db):
    t, h = _setup(client, db)
    d1, d2 = _days()
    r = client.post(f"/api/teachers/{t.id}/exceptions", headers=h,
                    json={"day": d1.isoformat(), "reason": "Nghỉ phép"})
    assert r.status_code == 201 and r.json()["affected_appointments"] == 0
    assert client.post(f"/api/teachers/{t.id}/exceptions", headers=h,
                       json={"day": d1.isoformat()}).status_code == 409
    assert len(_slots(client, h, t.id, d1, d2)) == 4
    client.delete(f"/api/teachers/{t.id}/exceptions/{r.json()['id']}", headers=h)
    assert len(_slots(client, h, t.id, d1, d2)) == 8


def test_booked_slot_disappears(client, db):
    t, h = _setup(client, db)
    parent = make_user(db, "ph_av2@test.vn", UserRole.PARENT)
    d1, _ = _days()
    first = _slots(client, h, t.id, d1, d1)[0]
    start = datetime.fromisoformat(first["start"]).astimezone(UTC)
    end = datetime.fromisoformat(first["end"]).astimezone(UTC)
    db.add(Appointment(teacher_id=t.id, parent_id=parent.id, start_at=start, end_at=end))
    db.flush()
    after = _slots(client, h, t.id, d1, d1)
    assert len(after) == 3 and first["start"] not in [s["start"] for s in after]


def test_settings_change_slot_length(client, db):
    t, h = _setup(client, db)
    client.patch(f"/api/teachers/{t.id}/settings", headers=h, json={"slot_minutes": 30})
    d1, _ = _days()
    assert len(_slots(client, h, t.id, d1, d1)) == 2


def test_slots_range_validation(client, db):
    t, h = _setup(client, db)
    r = client.get(f"/api/teachers/{t.id}/slots", headers=h,
                   params={"from": "2030-01-10", "to": "2030-01-01"})
    assert r.status_code == 422
    r = client.get(f"/api/teachers/{t.id}/slots", headers=h,
                   params={"from": "2030-01-01", "to": "2030-06-01"})
    assert r.status_code == 422
    assert client.get("/api/teachers/999999/slots", headers=h).status_code == 404
