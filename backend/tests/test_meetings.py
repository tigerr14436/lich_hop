from datetime import UTC, datetime, timedelta

from app.models import Appointment, AppointmentStatus, UserRole
from tests.conftest import login, make_user, needs_db

pytestmark = needs_db


def _when(days=2, hours=0):
    s = (datetime.now(UTC) + timedelta(days=days)).replace(minute=0, second=0, microsecond=0)
    s += timedelta(hours=hours)
    return s, s + timedelta(hours=1)


def _teacher(client, db, email):
    t = make_user(db, email, UserRole.TEACHER)
    return t, login(client, email)


def _create(client, h, participant_ids=(), start=None, **extra):
    s, e = start or _when()
    body = {"title": "Họp tổ Toán", "start_at": s.isoformat(), "end_at": e.isoformat(),
            "participant_ids": list(participant_ids), **extra}
    return client.post("/api/meetings", headers=h, json=body)


def test_create_meeting_with_participants(client, db):
    a, ha = _teacher(client, db, "t_m1@test.vn")
    b, hb = _teacher(client, db, "t_m2@test.vn")
    r = _create(client, ha, [b.id], online_link="https://meet.example.com/abc", location="Phòng 301")
    assert r.status_code == 201, r.text
    body = r.json()
    by_user = {p["user_id"]: p["response"] for p in body["participants"]}
    assert by_user == {a.id: "accepted", b.id: "invited"}
    assert body["total_invited"] == 2 and body["accepted"] == 1 and body["pending"] == 1
    assert body["online_link"] == "https://meet.example.com/abc"


def test_validation_rules(client, db):
    a, ha = _teacher(client, db, "t_m3@test.vn")
    parent = make_user(db, "p_m1@test.vn", UserRole.PARENT)
    hp = login(client, "p_m1@test.vn")
    assert _create(client, hp).status_code == 403                       # phụ huynh không tạo họp
    assert _create(client, ha, [parent.id]).status_code == 422          # không mời phụ huynh
    assert _create(client, ha, [999999]).status_code == 422             # người không tồn tại
    assert _create(client, ha, start=_when(days=-1)).status_code == 422  # giờ trong quá khứ
    assert _create(client, ha, online_link="ftp://x").status_code == 422
    s, e = _when()
    bad = client.post("/api/meetings", headers=ha, json={
        "title": "X", "start_at": e.isoformat(), "end_at": s.isoformat()})
    assert bad.status_code == 422                                       # kết thúc trước bắt đầu


def test_visibility(client, db):
    a, ha = _teacher(client, db, "t_m4@test.vn")
    b, hb = _teacher(client, db, "t_m5@test.vn")
    c, hc = _teacher(client, db, "t_m6@test.vn")
    mid = _create(client, ha, [b.id]).json()["id"]
    assert client.get(f"/api/meetings/{mid}", headers=hb).status_code == 200
    assert client.get(f"/api/meetings/{mid}", headers=hc).status_code == 404
    assert client.get("/api/meetings", headers=hc).json()["total"] == 0
    mine = client.get("/api/meetings?scope=upcoming", headers=hb).json()
    assert mine["total"] == 1 and mine["items"][0]["my_response"] == "invited"


def test_respond(client, db):
    a, ha = _teacher(client, db, "t_m7@test.vn")
    b, hb = _teacher(client, db, "t_m8@test.vn")
    admin = make_user(db, "adm_m1@test.vn", UserRole.ADMIN)
    had = login(client, "adm_m1@test.vn")
    mid = _create(client, ha, [b.id]).json()["id"]
    url = f"/api/meetings/{mid}/respond"
    assert client.post(url, headers=hb, json={"response": "invited"}).status_code == 422
    r = client.post(url, headers=hb, json={"response": "accepted"})
    assert r.status_code == 200 and r.json()["my_response"] == "accepted"
    r = client.post(url, headers=hb, json={"response": "declined"})
    assert r.json()["declined"] == 1 and r.json()["accepted"] == 1
    assert client.post(url, headers=had, json={"response": "accepted"}).status_code == 403
    assert admin.id  # Admin xem được nhưng không nằm trong danh sách mời


def test_update_time_resets_responses_and_permissions(client, db):
    a, ha = _teacher(client, db, "t_m9@test.vn")
    b, hb = _teacher(client, db, "t_n1@test.vn")
    mid = _create(client, ha, [b.id]).json()["id"]
    client.post(f"/api/meetings/{mid}/respond", headers=hb, json={"response": "accepted"})
    s, e = _when(days=2, hours=3)
    assert client.patch(f"/api/meetings/{mid}", headers=hb,
                        json={"title": "Hack"}).status_code == 403
    r = client.patch(f"/api/meetings/{mid}", headers=ha,
                     json={"start_at": s.isoformat(), "end_at": e.isoformat()})
    assert r.status_code == 200, r.text
    assert r.json()["pending"] == 1 and r.json()["accepted"] == 1  # người tạo vẫn accepted
    only_title = client.patch(f"/api/meetings/{mid}", headers=ha, json={"title": "Họp mới"})
    assert only_title.json()["title"] == "Họp mới" and only_title.json()["pending"] == 1


def test_cancel(client, db):
    a, ha = _teacher(client, db, "t_n2@test.vn")
    b, hb = _teacher(client, db, "t_n3@test.vn")
    mid = _create(client, ha, [b.id]).json()["id"]
    assert client.post(f"/api/meetings/{mid}/cancel", headers=hb).status_code == 403
    r = client.post(f"/api/meetings/{mid}/cancel", headers=ha)
    assert r.status_code == 200 and r.json()["cancelled_at"] is not None
    assert client.post(f"/api/meetings/{mid}/cancel", headers=ha).status_code == 409
    assert client.post(f"/api/meetings/{mid}/respond", headers=hb,
                       json={"response": "accepted"}).status_code == 409
    assert client.get("/api/meetings?scope=upcoming", headers=hb).json()["total"] == 0
    assert client.get("/api/meetings?scope=past", headers=hb).json()["total"] == 1


def test_add_and_remove_participants(client, db):
    a, ha = _teacher(client, db, "t_n4@test.vn")
    b, hb = _teacher(client, db, "t_n5@test.vn")
    c, hc = _teacher(client, db, "t_n6@test.vn")
    mid = _create(client, ha, [b.id]).json()["id"]
    r = client.post(f"/api/meetings/{mid}/participants", headers=ha, json={"user_ids": [c.id]})
    assert r.status_code == 200 and r.json()["total_invited"] == 3
    assert client.post(f"/api/meetings/{mid}/participants", headers=ha,
                       json={"user_ids": [c.id]}).status_code == 409
    assert client.delete(f"/api/meetings/{mid}/participants/{a.id}", headers=ha).status_code == 409
    assert client.delete(f"/api/meetings/{mid}/participants/{c.id}", headers=ha).status_code == 204
    assert client.get(f"/api/meetings/{mid}", headers=hc).status_code == 404  # bị gỡ thì không còn thấy


def test_conflict_warnings(client, db):
    a, ha = _teacher(client, db, "t_n7@test.vn")
    b, hb = _teacher(client, db, "t_n8@test.vn")
    c, hc = _teacher(client, db, "t_n9@test.vn")
    parent = make_user(db, "p_m2@test.vn", UserRole.PARENT)
    s, e = _when(days=3)

    # b có lịch hẹn với phụ huynh trùng giờ
    db.add(Appointment(teacher_id=b.id, parent_id=parent.id, start_at=s + timedelta(minutes=10),
                       end_at=s + timedelta(minutes=25), status=AppointmentStatus.CONFIRMED))
    db.flush()
    # c đã được mời họp khác trùng giờ
    assert _create(client, ha, [c.id], start=(s, e)).status_code == 201

    r = _create(client, ha, [b.id, c.id], start=(s + timedelta(minutes=30), e))
    assert r.status_code == 201, r.text
    warned = {w["user_id"]: w["reason"] for w in r.json()["warnings"]}
    assert b.id in warned and "lịch hẹn" in warned[b.id]
    assert c.id in warned and "cuộc họp" in warned[c.id]
