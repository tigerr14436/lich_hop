from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import (
    Appointment,
    AppointmentStatus,
    Meeting,
    MeetingParticipant,
    Notification,
    NotificationStatus,
    ParentStudent,
    ResponseStatus,
    Student,
    UserRole,
)
from app.services.notifications import queue, send_pending
from app.services.reminders import queue_reminders
from app.services.slots import school_tz
from tests.conftest import login, make_user, needs_db

pytestmark = needs_db

ALL_DAYS = [{"weekday": d, "start_time": "08:00", "end_time": "09:00"} for d in range(7)]


# ---------- helpers ----------
def _teacher(client, db, email):
    t = make_user(db, email, UserRole.TEACHER, name=f"GV {email}")
    h = login(client, email)
    client.put(f"/api/teachers/{t.id}/availability", headers=h, json={"rules": ALL_DAYS})
    client.patch(f"/api/teachers/{t.id}/settings", headers=h,
                 json={"slot_minutes": 15, "buffer_minutes": 0})
    return t, h


def _parent(client, db, email):
    p = make_user(db, email, UserRole.PARENT, name=f"PH {email}")
    s = Student(student_code=f"S-{email}"[:30], full_name=f"HS {email}")
    db.add(s)
    db.flush()
    db.add(ParentStudent(parent_id=p.id, student_id=s.id))
    db.flush()
    return p, s, login(client, email)


def _slots(client, h, tid, n=3):
    day = (datetime.now(school_tz()).date() + timedelta(days=n)).isoformat()
    r = client.get(f"/api/teachers/{tid}/slots", headers=h, params={"from": day, "to": day})
    return [s["start"] for s in r.json()["slots"]]


def _book(client, h, tid, sid, start):
    r = client.post("/api/appointments", headers=h,
                    json={"teacher_id": tid, "student_id": sid, "start_at": start, "note": "Hỏi điểm"})
    assert r.status_code == 201, r.text
    return r.json()


def _notes(db, **filters):
    q = select(Notification)
    for k, v in filters.items():
        q = q.where(getattr(Notification, k) == v)
    return list(db.scalars(q.order_by(Notification.id)))


def _drain(db, outbox):
    send_pending(db)
    mails, outbox[:] = list(outbox), []
    return mails


# ---------- lịch hẹn ----------
def test_booking_queues_and_sends_two_emails(client, db, outbox):
    t, ht = _teacher(client, db, "t_e1@test.vn")
    p, s, hp = _parent(client, db, "p_e1@test.vn")
    appt = _book(client, hp, t.id, s.id, _slots(client, hp, t.id)[0])

    notes = _notes(db, appointment_id=appt["id"])
    assert {n.user_id for n in notes} == {t.id, p.id}
    assert all(n.status == NotificationStatus.PENDING for n in notes)

    mails = _drain(db, outbox)
    assert {m["to"] for m in mails} == {"t_e1@test.vn", "p_e1@test.vn"}
    parent_mail = next(m for m in mails if m["to"] == "p_e1@test.vn")
    assert "chờ giáo viên xác nhận" in parent_mail["body"] and "Thứ" in parent_mail["body"]
    assert all(n.status == NotificationStatus.SENT for n in _notes(db, appointment_id=appt["id"]))
    assert _drain(db, outbox) == []  # không gửi lại lần hai


def test_confirm_reject_cancel_reschedule_emails(client, db, outbox):
    t, ht = _teacher(client, db, "t_e2@test.vn")
    p, s, hp = _parent(client, db, "p_e2@test.vn")
    slots = _slots(client, hp, t.id)
    appt = _book(client, hp, t.id, s.id, slots[0])
    _drain(db, outbox)

    client.post(f"/api/appointments/{appt['id']}/confirm", headers=ht)
    mails = _drain(db, outbox)
    assert [m["to"] for m in mails] == ["p_e2@test.vn"] and "xác nhận" in mails[0]["subject"]

    client.post(f"/api/appointments/{appt['id']}/reschedule", headers=hp, json={"start_at": slots[3]})
    assert {m["to"] for m in _drain(db, outbox)} == {"t_e2@test.vn", "p_e2@test.vn"}

    client.post(f"/api/appointments/{appt['id']}/cancel", headers=hp)
    mails = _drain(db, outbox)  # phụ huynh tự huỷ: chỉ báo giáo viên
    assert [m["to"] for m in mails] == ["t_e2@test.vn"]

    second = _book(client, hp, t.id, s.id, slots[1])
    _drain(db, outbox)
    client.post(f"/api/appointments/{second['id']}/reject", headers=ht, json={"reason": "Bận họp đột xuất"})
    mails = _drain(db, outbox)
    assert mails[0]["to"] == "p_e2@test.vn" and "Bận họp đột xuất" in mails[0]["body"]

    third = _book(client, hp, t.id, s.id, slots[2])
    _drain(db, outbox)
    client.post(f"/api/appointments/{third['id']}/cancel", headers=ht)  # giáo viên huỷ: báo phụ huynh
    assert [m["to"] for m in _drain(db, outbox)] == ["p_e2@test.vn"]


def test_inactive_user_gets_nothing(db):
    u = make_user(db, "off_e@test.vn", UserRole.PARENT, active=False)
    assert queue(db, u, "x", "s", "b") is None


# ---------- lỗi & thử lại ----------
def test_failure_retries_then_marks_failed(db, monkeypatch):
    u = make_user(db, "fail_e@test.vn", UserRole.TEACHER)
    n = queue(db, u, "x", "Chủ đề", "Nội dung")

    def boom(*_a, **_k):
        raise ConnectionRefusedError("SMTP down")

    monkeypatch.setattr("app.services.notifications.send_email", boom)
    assert send_pending(db)["retry"] >= 1
    db.refresh(n)
    assert n.status == NotificationStatus.PENDING and n.attempts == 1 and "SMTP down" in n.error
    send_pending(db)
    send_pending(db)
    db.refresh(n)
    assert n.status == NotificationStatus.FAILED and n.attempts == 3


# ---------- nhắc lịch ----------
def test_appointment_reminder_sent_once_and_again_after_reschedule(client, db, outbox):
    t = make_user(db, "t_e3@test.vn", UserRole.TEACHER)
    p = make_user(db, "p_e3@test.vn", UserRole.PARENT)
    now = datetime.now(UTC)
    old = now - timedelta(days=5)
    a = Appointment(teacher_id=t.id, parent_id=p.id, start_at=now + timedelta(hours=23),
                    end_at=now + timedelta(hours=23, minutes=15), status=AppointmentStatus.CONFIRMED,
                    created_at=old, updated_at=old)
    db.add(a)
    db.flush()

    assert queue_reminders(db, now) == 2
    assert queue_reminders(db, now) == 0  # không nhắc trùng
    assert {m["to"] for m in _drain(db, outbox)} == {"t_e3@test.vn", "p_e3@test.vn"}

    a.start_at, a.end_at, a.updated_at = (now + timedelta(hours=20), now + timedelta(hours=20, minutes=15), old)
    db.flush()
    assert queue_reminders(db, now) == 2  # đổi giờ => nhắc lại


def test_reminder_skips_fresh_far_pending_and_declined(client, db):
    t = make_user(db, "t_e4@test.vn", UserRole.TEACHER)
    p = make_user(db, "p_e4@test.vn", UserRole.PARENT)
    now = datetime.now(UTC)
    old = now - timedelta(days=5)
    kw = dict(teacher_id=t.id, parent_id=p.id, created_at=old, updated_at=old)
    db.add_all([
        Appointment(start_at=now + timedelta(hours=30), end_at=now + timedelta(hours=30, minutes=15),
                    status=AppointmentStatus.CONFIRMED, **kw),            # còn xa
        Appointment(start_at=now + timedelta(hours=5), end_at=now + timedelta(hours=5, minutes=15),
                    status=AppointmentStatus.PENDING, **kw),              # chưa xác nhận
        Appointment(start_at=now + timedelta(hours=6), end_at=now + timedelta(hours=6, minutes=15),
                    status=AppointmentStatus.CONFIRMED, teacher_id=t.id, parent_id=p.id),  # vừa tạo
    ])
    db.flush()
    assert queue_reminders(db, now) == 0


def test_meeting_reminder_skips_declined_and_cancelled(client, db, outbox):
    a = make_user(db, "t_e5@test.vn", UserRole.TEACHER)
    b = make_user(db, "t_e6@test.vn", UserRole.TEACHER)
    c = make_user(db, "t_e7@test.vn", UserRole.TEACHER)
    now = datetime.now(UTC)
    m = Meeting(title="Họp tổ", start_at=now + timedelta(hours=22), end_at=now + timedelta(hours=23),
                created_by=a.id, created_at=now - timedelta(days=3))
    cancelled = Meeting(title="Đã huỷ", start_at=now + timedelta(hours=21), end_at=now + timedelta(hours=22),
                        created_by=a.id, created_at=now - timedelta(days=3), cancelled_at=now)
    db.add_all([m, cancelled])
    db.flush()
    db.add_all([
        MeetingParticipant(meeting_id=m.id, user_id=a.id, response=ResponseStatus.ACCEPTED),
        MeetingParticipant(meeting_id=m.id, user_id=b.id, response=ResponseStatus.INVITED),
        MeetingParticipant(meeting_id=m.id, user_id=c.id, response=ResponseStatus.DECLINED),
        MeetingParticipant(meeting_id=cancelled.id, user_id=b.id, response=ResponseStatus.ACCEPTED),
    ])
    db.flush()
    assert queue_reminders(db, now) == 2
    assert {x["to"] for x in _drain(db, outbox)} == {"t_e5@test.vn", "t_e6@test.vn"}


# ---------- họp nội bộ ----------
def _meeting_body(offset_days, ids):
    s = (datetime.now(UTC) + timedelta(days=offset_days)).replace(minute=0, second=0, microsecond=0)
    return {"title": "Họp tổ Văn", "start_at": s.isoformat(), "end_at": (s + timedelta(hours=1)).isoformat(),
            "online_link": "https://meet.example.com/x", "participant_ids": ids}, s


def test_meeting_emails(client, db, outbox):
    make_user(db, "t_e8@test.vn", UserRole.TEACHER, name="Cô A")
    ha = login(client, "t_e8@test.vn")
    b = make_user(db, "t_e9@test.vn", UserRole.TEACHER, name="Cô B")
    hb = login(client, "t_e9@test.vn")
    body, start = _meeting_body(3, [b.id])

    mid = client.post("/api/meetings", headers=ha, json=body).json()["id"]
    mails = _drain(db, outbox)  # chỉ mời người khác, không gửi cho người tạo
    assert [m["to"] for m in mails] == ["t_e9@test.vn"]
    assert "Lời mời họp" in mails[0]["subject"] and "https://meet.example.com/x" in mails[0]["body"]

    client.post(f"/api/meetings/{mid}/respond", headers=hb, json={"response": "accepted"})
    mails = _drain(db, outbox)  # người tạo biết ai đã phản hồi
    assert [m["to"] for m in mails] == ["t_e8@test.vn"] and "xác nhận tham dự" in mails[0]["subject"]

    new_start = start + timedelta(hours=2)
    client.patch(f"/api/meetings/{mid}", headers=ha,
                 json={"start_at": new_start.isoformat(), "end_at": (new_start + timedelta(hours=1)).isoformat()})
    mails = _drain(db, outbox)
    assert [m["to"] for m in mails] == ["t_e9@test.vn"] and "xác nhận lại" in mails[0]["body"]

    client.patch(f"/api/meetings/{mid}", headers=ha, json={"description": "chỉ đổi mô tả"})
    assert _drain(db, outbox) == []  # đổi mô tả không làm phiền mọi người

    client.post(f"/api/meetings/{mid}/cancel", headers=ha)
    mails = _drain(db, outbox)
    assert [m["to"] for m in mails] == ["t_e9@test.vn"] and "huỷ" in mails[0]["subject"]


# ---------- API thông báo ----------
def test_notification_api(client, db, outbox):
    admin = make_user(db, "adm_e1@test.vn", UserRole.ADMIN)
    had = login(client, "adm_e1@test.vn")
    t = make_user(db, "t_f1@test.vn", UserRole.TEACHER)
    ht = login(client, "t_f1@test.vn")

    r = client.post("/api/notifications/test-email", headers=had)
    assert r.status_code == 200 and r.json()["status"] == "sent"
    assert outbox[-1]["to"] == "adm_e1@test.vn"
    assert client.post("/api/notifications/test-email", headers=ht).status_code == 403

    queue(db, t, "x", "Gửi cho giáo viên", "nội dung")
    mine = client.get("/api/notifications", headers=ht).json()
    assert mine["total"] == 1 and mine["items"][0]["subject"] == "Gửi cho giáo viên"
    assert client.get("/api/notifications/admin", headers=ht).status_code == 403
    assert client.get("/api/notifications/admin?status=pending", headers=had).json()["total"] >= 1
    assert admin.id


def test_retry_only_failed(client, db):
    admin = make_user(db, "adm_e2@test.vn", UserRole.ADMIN)
    had = login(client, "adm_e2@test.vn")
    n = queue(db, admin, "x", "s", "b")
    assert client.post(f"/api/notifications/{n.id}/retry", headers=had).status_code == 409
    n.status, n.attempts, n.error = NotificationStatus.FAILED, 3, "lỗi"
    db.flush()
    r = client.post(f"/api/notifications/{n.id}/retry", headers=had)
    assert r.status_code == 200 and r.json()["status"] == "pending" and r.json()["attempts"] == 0
