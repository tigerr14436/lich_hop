from datetime import UTC, datetime, timedelta

from app.models import (
    Appointment,
    AppointmentStatus,
    ParentStudent,
    Student,
    UserRole,
)
from app.services.slots import school_tz
from tests.conftest import login, make_user, needs_db

pytestmark = needs_db

ALL_DAYS = [{"weekday": d, "start_time": "08:00", "end_time": "09:00"} for d in range(7)]


def _day(n=3):
    return datetime.now(school_tz()).date() + timedelta(days=n)


def _teacher(client, db, email):
    t = make_user(db, email, UserRole.TEACHER)
    h = login(client, email)
    assert client.put(f"/api/teachers/{t.id}/availability", headers=h,
                      json={"rules": ALL_DAYS}).status_code == 200
    assert client.patch(f"/api/teachers/{t.id}/settings", headers=h,
                        json={"slot_minutes": 15, "buffer_minutes": 0}).status_code == 200
    return t, h


def _parent(client, db, email):
    p = make_user(db, email, UserRole.PARENT)
    s = Student(student_code=f"S-{email}"[:30], full_name=f"HS {email}")
    db.add(s)
    db.flush()
    db.add(ParentStudent(parent_id=p.id, student_id=s.id))
    db.flush()
    return p, s, login(client, email)


def _slots(client, h, tid, day=None):
    day = (day or _day()).isoformat()
    r = client.get(f"/api/teachers/{tid}/slots", headers=h, params={"from": day, "to": day})
    assert r.status_code == 200, r.text
    return [s["start"] for s in r.json()["slots"]]


def _book(client, h, tid, sid, start, note=None):
    return client.post("/api/appointments", headers=h,
                       json={"teacher_id": tid, "student_id": sid, "start_at": start, "note": note})


def test_book_success_and_slot_disappears(client, db):
    t, ht = _teacher(client, db, "t_a1@test.vn")
    p, s, hp = _parent(client, db, "p_a1@test.vn")
    slots = _slots(client, hp, t.id)
    r = _book(client, hp, t.id, s.id, slots[0], "Hỏi về điểm toán")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "pending" and body["teacher_name"] == t.full_name
    assert body["student_name"] == s.full_name and body["note"] == "Hỏi về điểm toán"
    assert slots[0] not in _slots(client, hp, t.id)


def test_two_parents_same_slot_second_gets_409(client, db):
    t, _ = _teacher(client, db, "t_a2@test.vn")
    p1, s1, h1 = _parent(client, db, "p_a2@test.vn")
    p2, s2, h2 = _parent(client, db, "p_a3@test.vn")
    start = _slots(client, h1, t.id)[0]
    assert _book(client, h1, t.id, s1.id, start).status_code == 201
    assert _book(client, h2, t.id, s2.id, start).status_code == 409


def test_slot_not_on_grid_rejected(client, db):
    t, _ = _teacher(client, db, "t_a3@test.vn")
    p, s, hp = _parent(client, db, "p_a4@test.vn")
    start = datetime.fromisoformat(_slots(client, hp, t.id)[0]) + timedelta(minutes=1)
    assert _book(client, hp, t.id, s.id, start.isoformat()).status_code == 409


def test_cannot_book_for_other_parents_child(client, db):
    t, _ = _teacher(client, db, "t_a4@test.vn")
    _, s_other, _ = _parent(client, db, "p_a5@test.vn")
    p, s, hp = _parent(client, db, "p_a6@test.vn")
    start = _slots(client, hp, t.id)[0]
    assert _book(client, hp, t.id, s_other.id, start).status_code == 403


def test_max_two_active_with_same_teacher(client, db):
    t, _ = _teacher(client, db, "t_a5@test.vn")
    p, s, hp = _parent(client, db, "p_a7@test.vn")
    slots = _slots(client, hp, t.id)
    assert _book(client, hp, t.id, s.id, slots[0]).status_code == 201
    assert _book(client, hp, t.id, s.id, slots[1]).status_code == 201
    r = _book(client, hp, t.id, s.id, slots[2])
    assert r.status_code == 409 and "tối đa" in r.json()["detail"]


def test_parent_double_booked_across_teachers_blocked_by_db(client, db):
    ta, _ = _teacher(client, db, "t_a6@test.vn")
    tb, _ = _teacher(client, db, "t_a7@test.vn")
    p, s, hp = _parent(client, db, "p_a8@test.vn")
    start = _slots(client, hp, ta.id)[0]
    assert _book(client, hp, ta.id, s.id, start).status_code == 201
    r = _book(client, hp, tb.id, s.id, start)
    assert r.status_code == 409 and "trùng" in r.json()["detail"]


def test_confirm_flow_and_permissions(client, db):
    t, ht = _teacher(client, db, "t_a8@test.vn")
    t2, ht2 = _teacher(client, db, "t_a9@test.vn")
    p, s, hp = _parent(client, db, "p_a9@test.vn")
    appt = _book(client, hp, t.id, s.id, _slots(client, hp, t.id)[0]).json()
    url = f"/api/appointments/{appt['id']}"
    assert client.post(f"{url}/confirm", headers=hp).status_code == 403   # phụ huynh không duyệt
    assert client.post(f"{url}/confirm", headers=ht2).status_code == 404  # giáo viên khác
    ok = client.post(f"{url}/confirm", headers=ht)
    assert ok.status_code == 200 and ok.json()["status"] == "confirmed"
    assert client.post(f"{url}/confirm", headers=ht).status_code == 409   # đã xác nhận rồi


def test_reject_requires_reason_and_frees_slot(client, db):
    t, ht = _teacher(client, db, "t_b1@test.vn")
    p1, s1, h1 = _parent(client, db, "p_b1@test.vn")
    p2, s2, h2 = _parent(client, db, "p_b2@test.vn")
    start = _slots(client, h1, t.id)[0]
    appt = _book(client, h1, t.id, s1.id, start).json()
    url = f"/api/appointments/{appt['id']}/reject"
    assert client.post(url, headers=ht, json={}).status_code == 422
    r = client.post(url, headers=ht, json={"reason": "Bận họp"})
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert r.json()["reject_reason"] == "Bận họp"
    assert _book(client, h2, t.id, s2.id, start).status_code == 201  # slot được giải phóng


def test_parent_cancel_frees_slot(client, db):
    t, _ = _teacher(client, db, "t_b2@test.vn")
    p, s, hp = _parent(client, db, "p_b3@test.vn")
    start = _slots(client, hp, t.id)[0]
    appt = _book(client, hp, t.id, s.id, start).json()
    r = client.post(f"/api/appointments/{appt['id']}/cancel", headers=hp)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert start in _slots(client, hp, t.id)
    assert client.post(f"/api/appointments/{appt['id']}/cancel", headers=hp).status_code == 409


def test_cancel_within_24h_parent_blocked_teacher_allowed(client, db):
    t, ht = _teacher(client, db, "t_b3@test.vn")
    p, s, hp = _parent(client, db, "p_b4@test.vn")
    now = datetime.now(UTC)
    a = Appointment(teacher_id=t.id, parent_id=p.id, student_id=s.id,
                    start_at=now + timedelta(hours=5), end_at=now + timedelta(hours=5, minutes=15),
                    status=AppointmentStatus.CONFIRMED)
    db.add(a)
    db.flush()
    url = f"/api/appointments/{a.id}/cancel"
    r = client.post(url, headers=hp)
    assert r.status_code == 409 and "24" in r.json()["detail"]
    ok = client.post(url, headers=ht)
    assert ok.status_code == 200 and ok.json()["status"] == "cancelled"


def test_reschedule(client, db):
    t, ht = _teacher(client, db, "t_b4@test.vn")
    p1, s1, h1 = _parent(client, db, "p_b5@test.vn")
    p2, s2, h2 = _parent(client, db, "p_b6@test.vn")
    slots = _slots(client, h1, t.id)
    appt = _book(client, h1, t.id, s1.id, slots[0]).json()
    url = f"/api/appointments/{appt['id']}"
    client.post(f"{url}/confirm", headers=ht)

    assert client.post(f"{url}/reschedule", headers=h1, json={"start_at": slots[0]}).status_code == 422
    assert _book(client, h2, t.id, s2.id, slots[2]).status_code == 201
    assert client.post(f"{url}/reschedule", headers=h1, json={"start_at": slots[2]}).status_code == 409

    r = client.post(f"{url}/reschedule", headers=h1, json={"start_at": slots[3]})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending"  # phải được duyệt lại
    assert datetime.fromisoformat(r.json()["start_at"]) == datetime.fromisoformat(slots[3])
    after = _slots(client, h1, t.id)
    assert slots[0] in after and slots[3] not in after
    assert client.post(f"{url}/reschedule", headers=ht,
                       json={"start_at": slots[1]}).status_code == 403  # giáo viên không đổi hộ


def test_auto_confirm(client, db):
    t, ht = _teacher(client, db, "t_b5@test.vn")
    client.patch(f"/api/teachers/{t.id}/settings", headers=ht, json={"auto_confirm": True})
    p, s, hp = _parent(client, db, "p_b7@test.vn")
    r = _book(client, hp, t.id, s.id, _slots(client, hp, t.id)[0])
    assert r.status_code == 201 and r.json()["status"] == "confirmed"


def test_complete_only_after_start(client, db):
    t, ht = _teacher(client, db, "t_b6@test.vn")
    p, s, hp = _parent(client, db, "p_b8@test.vn")
    now = datetime.now(UTC)
    past = Appointment(teacher_id=t.id, parent_id=p.id, student_id=s.id,
                       start_at=now - timedelta(hours=2), end_at=now - timedelta(hours=2) + timedelta(minutes=15),
                       status=AppointmentStatus.CONFIRMED)
    db.add(past)
    db.flush()
    r = client.post(f"/api/appointments/{past.id}/complete", headers=ht)
    assert r.status_code == 200 and r.json()["status"] == "completed"

    future = _book(client, hp, t.id, s.id, _slots(client, hp, t.id)[0]).json()
    client.post(f"/api/appointments/{future['id']}/confirm", headers=ht)
    assert client.post(f"/api/appointments/{future['id']}/complete", headers=ht).status_code == 409


def test_listing_is_scoped_per_user(client, db):
    t, ht = _teacher(client, db, "t_b7@test.vn")
    p1, s1, h1 = _parent(client, db, "p_b9@test.vn")
    p2, s2, h2 = _parent(client, db, "p_c1@test.vn")
    slots = _slots(client, h1, t.id)
    a1 = _book(client, h1, t.id, s1.id, slots[0]).json()
    _book(client, h2, t.id, s2.id, slots[1])

    mine = client.get("/api/appointments", headers=h1).json()
    assert mine["total"] == 1 and mine["items"][0]["id"] == a1["id"]
    assert client.get("/api/appointments", headers=ht).json()["total"] == 2
    assert client.get("/api/appointments?scope=upcoming", headers=h1).json()["total"] == 1
    assert client.get("/api/appointments?scope=past", headers=h1).json()["total"] == 0
    assert client.get(f"/api/appointments/{a1['id']}", headers=h2).status_code == 404
    assert client.get("/api/appointments").status_code == 401
